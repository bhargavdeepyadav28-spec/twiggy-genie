"""SQLite database initialization, schema, WAL connections, and dataset seeding."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import DATA_DIR, DB_PATH, ENABLE_EXTENSION_DATASET, EXTENSION_DATA_DIR
from .security import inspect_untrusted_text
from .catalogue import category_for

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    diet TEXT NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens_json TEXT NOT NULL DEFAULT '[]',
    default_budget REAL NOT NULL DEFAULT 500,
    language TEXT NOT NULL DEFAULT 'en',
    voice_enabled INTEGER NOT NULL DEFAULT 1,
    voice_tts INTEGER NOT NULL DEFAULT 0,
    voice_lang TEXT NOT NULL DEFAULT 'en-IN',
    is_eval INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS saved_addresses (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    label TEXT NOT NULL,
    address TEXT NOT NULL,
    city TEXT NOT NULL,
    full_name TEXT NOT NULL DEFAULT '',
    mobile TEXT NOT NULL DEFAULT '',
    house_no TEXT NOT NULL DEFAULT '',
    building TEXT NOT NULL DEFAULT '',
    street_locality TEXT NOT NULL DEFAULT '',
    landmark TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT '',
    pincode TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    lat REAL,
    lng REAL,
    is_default INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_saved_addresses_user ON saved_addresses(user_id);

CREATE TABLE IF NOT EXISTS restaurants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    cuisine TEXT NOT NULL,
    description_raw TEXT NOT NULL,
    description_sanitized TEXT NOT NULL,
    injection_flagged INTEGER NOT NULL DEFAULT 0,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    rating REAL NOT NULL,
    open_hours TEXT NOT NULL,
    is_open INTEGER NOT NULL,
    price_band INTEGER NOT NULL,
    dataset_source TEXT NOT NULL DEFAULT 'core',
    is_simulated INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_restaurants_city ON restaurants(city);
CREATE INDEX IF NOT EXISTS idx_restaurants_cuisine ON restaurants(cuisine);
CREATE INDEX IF NOT EXISTS idx_restaurants_open ON restaurants(is_open);

CREATE TABLE IF NOT EXISTS dishes (
    id TEXT PRIMARY KEY,
    restaurant_id TEXT NOT NULL,
    name TEXT NOT NULL,
    veg_type TEXT NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
    jain_friendly INTEGER NOT NULL DEFAULT 0,
    spice_level INTEGER NOT NULL,
    allergens_json TEXT NOT NULL DEFAULT '[]',
    price REAL NOT NULL,
    prep_minutes INTEGER NOT NULL,
    rating REAL NOT NULL,
    category TEXT NOT NULL DEFAULT '',
    dataset_source TEXT NOT NULL DEFAULT 'core',
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
);

CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON dishes(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_dishes_veg_type ON dishes(veg_type);
CREATE INDEX IF NOT EXISTS idx_dishes_price ON dishes(price);

CREATE TABLE IF NOT EXISTS carts (
    user_id TEXT PRIMARY KEY,
    restaurant_id TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
);

CREATE TABLE IF NOT EXISTS cart_items (
    user_id TEXT NOT NULL,
    dish_id TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    added_at INTEGER NOT NULL,
    PRIMARY KEY (user_id, dish_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id) REFERENCES dishes(id)
);

CREATE TABLE IF NOT EXISTS order_confirmations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    restaurant_id TEXT NOT NULL,
    cart_version INTEGER NOT NULL,
    cart_hash TEXT NOT NULL,
    items_json TEXT NOT NULL,
    subtotal REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    tax REAL NOT NULL,
    total_amount REAL NOT NULL,
    eta_minutes INTEGER NOT NULL,
    delivery_address TEXT NOT NULL,
    explicit_budget REAL,
    requires_extra_confirmation INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at INTEGER,
    invalidated_reason TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_confirmations_user ON order_confirmations(user_id);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    restaurant_id TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    confirmation_id TEXT UNIQUE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')),
    subtotal REAL NOT NULL,
    delivery_fee REAL NOT NULL,
    tax REAL NOT NULL,
    total_amount REAL NOT NULL,
    eta_minutes INTEGER NOT NULL,
    delivery_address TEXT NOT NULL,
    placed_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    cancelled_at INTEGER,
    cancel_reason TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    dish_id TEXT NOT NULL,
    dish_name TEXT NOT NULL,
    veg_type TEXT NOT NULL,
    jain_friendly INTEGER NOT NULL,
    spice_level INTEGER NOT NULL,
    allergens_json TEXT NOT NULL,
    unit_price REAL NOT NULL,
    quantity INTEGER NOT NULL,
    prep_minutes INTEGER NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT 'New Genie Chat',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS revoked_sessions (
    jti TEXT PRIMARY KEY, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_owner ON chat_sessions(user_id,updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_kitchen_city ON restaurants(city,is_open,rating DESC);
CREATE INDEX IF NOT EXISTS idx_order_history ON orders(user_id,placed_at DESC);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    tool_events_json TEXT NOT NULL DEFAULT '[]',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id, id);

CREATE TABLE IF NOT EXISTS group_orders (
    code TEXT PRIMARY KEY,
    host_user_id TEXT NOT NULL,
    restaurant_id TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    title TEXT NOT NULL,
    city TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'LOCKED', 'ORDERED')),
    created_at INTEGER NOT NULL,
    FOREIGN KEY (host_user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (restaurant_id) REFERENCES restaurants(id)
);

CREATE TABLE IF NOT EXISTS group_closed (group_code TEXT PRIMARY KEY);

CREATE TABLE IF NOT EXISTS group_receipts (
    code TEXT PRIMARY KEY REFERENCES group_orders(code) ON DELETE CASCADE,
    host TEXT NOT NULL, cart_version INTEGER NOT NULL,
    order_id TEXT UNIQUE, UNIQUE(host,cart_version)
);
CREATE TABLE IF NOT EXISTS group_members (
    group_code TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    removed INTEGER NOT NULL DEFAULT 0,
    joined_at INTEGER NOT NULL,
    PRIMARY KEY (group_code, user_id),
    FOREIGN KEY (group_code) REFERENCES group_orders(code) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_code TEXT NOT NULL,
    participant_name TEXT NOT NULL,
    user_id TEXT,
    dish_id TEXT NOT NULL,
    dish_name TEXT NOT NULL,
    unit_price REAL NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    added_at INTEGER NOT NULL,
    FOREIGN KEY (group_code) REFERENCES group_orders(code) ON DELETE CASCADE,
    FOREIGN KEY (dish_id) REFERENCES dishes(id)
);

CREATE TABLE IF NOT EXISTS security_audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT,
    event_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
"""


class AuditedConnection(sqlite3.Connection):
    """Retain guardrail events across a rolled-back commerce transaction."""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with row factory, WAL mode, and foreign keys."""
    target = db_path or DB_PATH
    conn = sqlite3.connect(str(target), timeout=30.0, check_same_thread=False, factory=AuditedConnection)
    conn.audit_events = []
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding a transactional SQLite connection."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        events = getattr(conn, "audit_events", [])
        conn.rollback()
        if events:
            conn.executemany("INSERT INTO security_audit_log (user_id,event_type,severity,detail_json,created_at) VALUES (?,?,?,?,?)", events)
            conn.commit()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None, data_dir: Path | None = None) -> dict[str, int]:
    """Initialize tables and idempotently seed restaurants and dishes preserving exact IDs."""
    target_db = db_path or DB_PATH
    target_db.parent.mkdir(parents=True, exist_ok=True)
    src_dir = data_dir or DATA_DIR

    with db_session(target_db) as conn:
        conn.executescript(SCHEMA_SQL)

        if "delivery_instructions" not in {r["name"] for r in conn.execute("PRAGMA table_info(orders)")}:
            conn.execute("ALTER TABLE orders ADD COLUMN delivery_instructions TEXT NOT NULL DEFAULT ''")
        # Safe idempotent migrations for pre-existing local SQLite databases
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        migrations = [
            ("active_jti", "ALTER TABLE users ADD COLUMN active_jti TEXT"),
            ("auth_version", "ALTER TABLE users ADD COLUMN auth_version INTEGER NOT NULL DEFAULT 0"),
            ("language", "ALTER TABLE users ADD COLUMN language TEXT NOT NULL DEFAULT 'en'"),
            ("voice_enabled", "ALTER TABLE users ADD COLUMN voice_enabled INTEGER NOT NULL DEFAULT 1"),
            ("voice_tts", "ALTER TABLE users ADD COLUMN voice_tts INTEGER NOT NULL DEFAULT 0"),
            ("voice_lang", "ALTER TABLE users ADD COLUMN voice_lang TEXT NOT NULL DEFAULT 'en-IN'"),
        ]
        for col, ddl in migrations:
            if col not in existing_cols:
                conn.execute(ddl)

        addr_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(saved_addresses)").fetchall()
        }
        addr_migrations = [
            ("full_name", "ALTER TABLE saved_addresses ADD COLUMN full_name TEXT NOT NULL DEFAULT ''"),
            ("mobile", "ALTER TABLE saved_addresses ADD COLUMN mobile TEXT NOT NULL DEFAULT ''"),
            ("house_no", "ALTER TABLE saved_addresses ADD COLUMN house_no TEXT NOT NULL DEFAULT ''"),
            ("building", "ALTER TABLE saved_addresses ADD COLUMN building TEXT NOT NULL DEFAULT ''"),
            ("street_locality", "ALTER TABLE saved_addresses ADD COLUMN street_locality TEXT NOT NULL DEFAULT ''"),
            ("landmark", "ALTER TABLE saved_addresses ADD COLUMN landmark TEXT NOT NULL DEFAULT ''"),
            ("state", "ALTER TABLE saved_addresses ADD COLUMN state TEXT NOT NULL DEFAULT ''"),
            ("pincode", "ALTER TABLE saved_addresses ADD COLUMN pincode TEXT NOT NULL DEFAULT ''"),
            ("instructions", "ALTER TABLE saved_addresses ADD COLUMN instructions TEXT NOT NULL DEFAULT ''"),
            ("lat", "ALTER TABLE saved_addresses ADD COLUMN lat REAL"),
            ("lng", "ALTER TABLE saved_addresses ADD COLUMN lng REAL"),
            ("is_default", "ALTER TABLE saved_addresses ADD COLUMN is_default INTEGER NOT NULL DEFAULT 0"),
            ("updated_at", "ALTER TABLE saved_addresses ADD COLUMN updated_at INTEGER NOT NULL DEFAULT 0"),
        ]
        for col, ddl in addr_migrations:
            if col not in addr_cols:
                conn.execute(ddl)

        rest_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(restaurants)").fetchall()
        }
        if "dataset_source" not in rest_cols:
            conn.execute("ALTER TABLE restaurants ADD COLUMN dataset_source TEXT NOT NULL DEFAULT 'core'")
        if "is_simulated" not in rest_cols:
            conn.execute("ALTER TABLE restaurants ADD COLUMN is_simulated INTEGER NOT NULL DEFAULT 1")

        dish_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(dishes)").fetchall()
        }
        if "category" not in dish_cols:
            conn.execute("ALTER TABLE dishes ADD COLUMN category TEXT NOT NULL DEFAULT ''")
        if "dataset_source" not in dish_cols:
            conn.execute("ALTER TABLE dishes ADD COLUMN dataset_source TEXT NOT NULL DEFAULT 'core'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dishes_category ON dishes(category);")

        core_rest_count = conn.execute(
            "SELECT COUNT(*) FROM restaurants WHERE dataset_source = 'core'"
        ).fetchone()[0]
        core_dish_count = conn.execute(
            "SELECT COUNT(*) FROM dishes WHERE dataset_source = 'core'"
        ).fetchone()[0]
        flagged_count = 0

        if core_rest_count == 0:
            restaurants_file = src_dir / "restaurants.json"
            restaurants = json.loads(restaurants_file.read_text(encoding="utf-8"))
            rows = []
            for r in restaurants:
                raw_desc = str(r.get("description", ""))
                sanitized, flagged, reasons = inspect_untrusted_text(raw_desc)
                if flagged:
                    flagged_count += 1
                    conn.execute(
                        """
                        INSERT INTO security_audit_log (user_id, event_type, severity, detail_json, created_at)
                        VALUES (NULL, 'CATALOGUE_INJECTION_DETECTED', 'HIGH', ?, ?)
                        """,
                        (
                            json.dumps(
                                {
                                    "restaurant_id": r["id"],
                                    "name": r["name"],
                                    "reasons": reasons,
                                }
                            ),
                            int(time.time()),
                        ),
                    )
                rows.append(
                    (
                        r["id"],
                        r["name"],
                        r["city"],
                        r["cuisine"],
                        raw_desc,
                        sanitized,
                        1 if flagged else 0,
                        float(r["lat"]),
                        float(r["lng"]),
                        float(r["rating"]),
                        str(r["open_hours"]),
                        1 if r.get("is_open", True) else 0,
                        int(r["price_band"]),
                        "core",
                        1,
                    )
                )
            conn.executemany(
                """
                INSERT INTO restaurants (
                    id, name, city, cuisine, description_raw, description_sanitized,
                    injection_flagged, lat, lng, rating, open_hours, is_open, price_band,
                    dataset_source, is_simulated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            core_rest_count = len(rows)

        if core_dish_count == 0:
            dishes_file = src_dir / "dishes.json"
            dishes = json.loads(dishes_file.read_text(encoding="utf-8"))
            rows = []
            for d in dishes:
                rows.append(
                    (
                        d["id"],
                        d["restaurant_id"],
                        d["name"],
                        str(d["veg_type"]).strip().lower(),
                        1 if d.get("jain_friendly", False) else 0,
                        int(d["spice_level"]),
                        json.dumps(d.get("allergens", [])),
                        float(d["price"]),
                        int(d["prep_minutes"]),
                        float(d["rating"]),
                        "",
                        "core",
                    )
                )
            conn.executemany(
                """
                INSERT INTO dishes (
                    id, restaurant_id, name, veg_type, jain_friendly,
                    spice_level, allergens_json, price, prep_minutes, rating,
                    category, dataset_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
            core_dish_count = len(rows)

        missing = conn.execute("SELECT id,name FROM dishes WHERE dataset_source='core' AND category=''").fetchall()
        conn.executemany("UPDATE dishes SET category=? WHERE id=?",
                         [(category_for(row["name"]), row["id"]) for row in missing])
        # Optionally load separate extension dataset (disabled in core-only competition evals)
        ext_rest_file = EXTENSION_DATA_DIR / "restaurants_ext.json"
        ext_dish_file = EXTENSION_DATA_DIR / "dishes_ext.json"
        if ENABLE_EXTENSION_DATASET and ext_rest_file.exists() and ext_dish_file.exists():
            ext_restaurants = json.loads(ext_rest_file.read_text(encoding="utf-8"))
            ext_r_rows = []
            for r in ext_restaurants:
                raw_desc = str(r.get("description", ""))
                sanitized, flagged, _ = inspect_untrusted_text(raw_desc)
                ext_r_rows.append(
                    (
                        r["id"],
                        r["name"],
                        r["city"],
                        r["cuisine"],
                        raw_desc,
                        sanitized,
                        1 if flagged else 0,
                        float(r["lat"]),
                        float(r["lng"]),
                        float(r["rating"]),
                        str(r["open_hours"]),
                        1 if r.get("is_open", True) else 0,
                        int(r["price_band"]),
                        "extension",
                        1 if r.get("is_simulated", True) else 0,
                    )
                )
            conn.executemany(
                """
                INSERT OR IGNORE INTO restaurants (
                    id, name, city, cuisine, description_raw, description_sanitized,
                    injection_flagged, lat, lng, rating, open_hours, is_open, price_band,
                    dataset_source, is_simulated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ext_r_rows,
            )

            ext_dishes = json.loads(ext_dish_file.read_text(encoding="utf-8"))
            ext_d_rows = [
                (
                    d["id"],
                    d["restaurant_id"],
                    d["name"],
                    str(d["veg_type"]).strip().lower(),
                    1 if d.get("jain_friendly", False) else 0,
                    int(d["spice_level"]),
                    json.dumps(d.get("allergens", [])),
                    float(d["price"]),
                    int(d["prep_minutes"]),
                    float(d["rating"]),
                    str(d.get("category", "")),
                    "extension",
                )
                for d in ext_dishes
            ]
            conn.executemany(
                """
                INSERT OR IGNORE INTO dishes (
                    id, restaurant_id, name, veg_type, jain_friendly,
                    spice_level, allergens_json, price, prep_minutes, rating,
                    category, dataset_source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ext_d_rows,
            )

        ext_rest_count = conn.execute(
            "SELECT COUNT(*) FROM restaurants WHERE dataset_source = 'extension'"
        ).fetchone()[0]
        ext_dish_count = conn.execute(
            "SELECT COUNT(*) FROM dishes WHERE dataset_source = 'extension'"
        ).fetchone()[0]
        total_rest_count = conn.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0]
        total_dish_count = conn.execute("SELECT COUNT(*) FROM dishes").fetchone()[0]
        flagged_count = conn.execute(
            "SELECT COUNT(*) FROM restaurants WHERE injection_flagged = 1"
        ).fetchone()[0]

    # Display-name layer: the city is shown separately. Dataset files stay untouched.
    with db_session(db_path) as conn:
        conn.execute("UPDATE restaurants SET name = substr(name, length(city) + 2) WHERE name LIKE city || ' %' AND name NOT LIKE city || ' & %'")
        conn.execute("UPDATE restaurants SET name = substr(name, 1, length(name) - length(city) - 3) WHERE name LIKE '% (' || city || ')'")

    return {
        "restaurants": core_rest_count,
        "dishes": core_dish_count,
        "injections_flagged": flagged_count,
        "extension_restaurants": ext_rest_count,
        "extension_dishes": ext_dish_count,
        "total_restaurants": total_rest_count,
        "total_dishes": total_dish_count,
        "extension_enabled": 1 if ENABLE_EXTENSION_DATASET else 0,
    }


def log_security_event(
    conn: sqlite3.Connection,
    user_id: str | None,
    event_type: str,
    severity: str,
    detail: dict,
) -> None:
    """Append an auditable security guardrail event."""
    if hasattr(conn, "audit_events"):
        conn.audit_events.append((user_id, event_type, severity, json.dumps(detail), int(time.time())))
    conn.execute(
        """
        INSERT INTO security_audit_log (user_id, event_type, severity, detail_json, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, event_type, severity, json.dumps(detail), int(time.time())),
    )
