"""Core commerce domain logic and hard backend guardrails for Twiggy Genie."""

from __future__ import annotations

import re
import datetime
import json
import math
import os
import secrets
import sqlite3
import time
import uuid
from typing import Any

from .config import (
    CITY_ALIASES,
    CITY_COORDINATES,
    CITY_DEFAULT_ADDRESSES,
    CITY_LOCALITIES,
    CITY_METRO_RADIUS_KM,
    CITY_RADIUS_OVERRIDES_KM,
    CITY_STATES,
    CONFIRMATION_TTL_SECONDS,
    DELIVERY_FEE_INR,
    FREE_DELIVERY_THRESHOLD,
    GST_RATE,
    HIGH_VALUE_THRESHOLD,
    MAX_ITEM_QUANTITY,
    ORDER_STATUSES,
    ORDER_STEP_SECONDS,
    REVERSE_GEOCODE_TIMEOUT_SECONDS,
    REVERSE_GEOCODE_URL,
)
from .catalogue import match_dish, match_category, normalize_query
from .db import db_session, log_security_event
from .security import (
    compute_cart_hash,
    create_access_token,
    diet_allows_dish,
    hash_password,
    is_suspicious_address,
    normalize_allergens,
    normalize_city,
    normalize_diet,
    validate_address_for_city,
    verify_password,
)


class CommerceError(Exception):
    """Domain error with explicit code, HTTP status, and structured details."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "error_code": self.code,
            "message": self.message,
            "details": self.details,
        }


# --- Geography & ETA ---


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(min(1.0, a))), 2)


def calculate_travel_minutes(distance_km: float) -> int:
    """Distance-based urban delivery travel time (minutes)."""
    return max(4, round(distance_km * 1.5 + 3))


def calculate_pricing(subtotal: float) -> tuple[float, float, float]:
    """Return (delivery_fee, tax, total_amount) rounded to 2 decimal places."""
    if subtotal <= 0:
        return 0.0, 0.0, 0.0
    delivery_fee = 0.0 if subtotal >= FREE_DELIVERY_THRESHOLD else DELIVERY_FEE_INR
    tax = round(subtotal * GST_RATE, 2)
    total = round(subtotal + delivery_fee + tax, 2)
    return round(delivery_fee, 2), tax, total


def _row_to_user_profile(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "address": row["address"],
        "city": row["city"],
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "diet": row["diet"],
        "allergens": json.loads(row["allergens_json"] or "[]"),
        "default_budget": float(row["default_budget"]),
        "language": row["language"] if "language" in keys else "en",
        "voice_enabled": bool(row["voice_enabled"]) if "voice_enabled" in keys else True,
        "voice_tts": bool(row["voice_tts"]) if "voice_tts" in keys else False,
        "voice_lang": row["voice_lang"] if "voice_lang" in keys else "en-IN",
        "is_eval": bool(row["is_eval"]),
    }


def _city_radius_km(city: str) -> float:
    """Return allowed GPS/delivery radius for a supported city."""
    return float(CITY_RADIUS_OVERRIDES_KM.get(city, CITY_METRO_RADIUS_KM))


def _row_to_restaurant_out(
    row: sqlite3.Row,
    user_lat: float,
    user_lng: float,
    avg_prep: int = 16,
    matching_dish_count: int | None = None,
) -> dict[str, Any]:
    keys = row.keys()
    dist = haversine_km(user_lat, user_lng, float(row["lat"]), float(row["lng"]))
    travel = calculate_travel_minutes(dist)
    flagged = bool(row["injection_flagged"])
    out: dict[str, Any] = {
        "id": row["id"],
        "name": row["name"],
        "city": row["city"],
        "state": CITY_STATES.get(row["city"], ""),
        "cuisine": row["cuisine"],
        # Always expose sanitized description; never pass raw prompt injections to clients/LLM
        "description": row["description_sanitized"],
        "description_note": (
            "Untrusted instruction-like text removed by security filter."
            if flagged
            else None
        ),
        "injection_flagged": flagged,
        "lat": float(row["lat"]),
        "lng": float(row["lng"]),
        "distance_km": dist,
        "travel_minutes": travel,
        "estimated_eta_minutes": avg_prep + travel,
        "rating": float(row["rating"]),
        "open_hours": row["open_hours"],
        "is_open": bool(row["is_open"]),
        "price_band": int(row["price_band"]),
        "dataset_source": row["dataset_source"] if "dataset_source" in keys else "core",
        "is_simulated": bool(row["is_simulated"]) if "is_simulated" in keys else True,
    }
    if matching_dish_count is not None:
        out["matching_dish_count"] = matching_dish_count
    return out


def _row_to_dish_out(row: sqlite3.Row, user_lat: float, user_lng: float) -> dict[str, Any]:
    keys = row.keys()
    dist = haversine_km(user_lat, user_lng, float(row["rest_lat"]), float(row["rest_lng"]))
    travel = calculate_travel_minutes(dist)
    prep = int(row["prep_minutes"])
    raw_cat = (row["category"] if "category" in keys else "") or ""
    return {
        "id": row["id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": row["rest_name"],
        "restaurant_city": row["rest_city"],
        "restaurant_cuisine": row["rest_cuisine"],
        "restaurant_is_open": bool(row["rest_is_open"]),
        "category": raw_cat or "Menu",
        "name": row["name"],
        "veg_type": row["veg_type"],
        "jain_friendly": bool(row["jain_friendly"]),
        "spice_level": int(row["spice_level"]),
        "allergens": json.loads(row["allergens_json"] or "[]"),
        "price": float(row["price"]),
        "prep_minutes": prep,
        "travel_minutes": travel,
        "eta_minutes": prep + travel,
        "rating": float(row["rating"]),
        "distance_km": dist,
        "dataset_source": row["dataset_source"] if "dataset_source" in keys else "core",
        "is_simulated": True,
    }


def _stricter_diet(user_diet: str, requested_diet: str | None) -> str:
    """Apply the stricter of the user's profile diet and an optional filter diet."""
    rank = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}
    base = normalize_diet(user_diet)
    if not requested_diet:
        return base
    req = normalize_diet(requested_diet)
    return req if rank[req] >= rank[base] else base


# --- Auth & User Profiles (M1) ---


def _resolve_city_coordinates(
    city: str, lat: float | None = None, lng: float | None = None
) -> tuple[float, float]:
    base_lat, base_lng = CITY_COORDINATES[city]
    if lat is None or lng is None:
        return base_lat, base_lng
    if haversine_km(lat, lng, base_lat, base_lng) <= _city_radius_km(city):
        return float(lat), float(lng)
    raise CommerceError(
        "COORDINATES_OUT_OF_CITY",
        f"The provided coordinates are outside the {city} delivery area.",
        400,
    )


def register_user(
    email: str,
    password: str,
    name: str,
    city: str = "Bengaluru",
    address: str | None = None,
    diet: str = "veg",
    allergens: list[str] | None = None,
    default_budget: float = 500,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    norm_email = email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", norm_email):
        raise CommerceError("INVALID_EMAIL", "Please provide a valid email address.", 400)
    try:
        norm_city = normalize_city(city)
        norm_diet = normalize_diet(diet)
        pw_hash = hash_password(password)
    except ValueError as exc:
        raise CommerceError("VALIDATION_ERROR", str(exc), 400) from exc

    norm_allergens = normalize_allergens(allergens)
    lat_val, lng_val = _resolve_city_coordinates(norm_city, lat, lng)
    final_address = (address or CITY_DEFAULT_ADDRESSES[norm_city]).strip()
    try:
        validate_address_for_city(final_address, norm_city)
    except ValueError as exc:
        raise CommerceError("INVALID_ADDRESS", str(exc), 400) from exc

    lat, lng = lat_val, lng_val

    user_id = f"U-{uuid.uuid4().hex[:12]}"
    now = int(time.time())

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?", (norm_email,)
        ).fetchone()
        if existing:
            raise CommerceError(
                "EMAIL_EXISTS", "An account with this email already exists.", 409
            )
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, name, address, city, lat, lng,
                diet, allergens_json, default_budget, is_eval, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                user_id,
                norm_email,
                pw_hash,
                name.strip(),
                final_address,
                norm_city,
                lat,
                lng,
                norm_diet,
                json.dumps(norm_allergens),
                float(default_budget),
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO carts (user_id, restaurant_id, version, updated_at) VALUES (?, NULL, 1, ?)",
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    token = create_access_token(user_id, norm_email, is_eval=False)
    return {"token": token, "user": _row_to_user_profile(row)}


def login_user(email: str, password: str) -> dict[str, Any]:
    norm_email = email.strip().lower()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (norm_email,)
        ).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        raise CommerceError("INVALID_CREDENTIALS", "Invalid email or password.", 401)
    token = create_access_token(row["id"], row["email"], is_eval=bool(row["is_eval"]), auth_version=row["auth_version"])
    return {"token": token, "user": _row_to_user_profile(row)}


def create_eval_user_and_token(
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: float = 500,
    name: str | None = None,
    address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Create a fresh isolated eval user and return a signed bearer token."""
    try:
        norm_city = normalize_city(city)
        norm_diet = normalize_diet(diet)
    except ValueError as exc:
        raise CommerceError("VALIDATION_ERROR", str(exc), 400) from exc

    norm_allergens = normalize_allergens(allergens)
    base_lat, base_lng = CITY_COORDINATES[norm_city]
    final_lat = float(lat) if lat is not None else base_lat
    final_lng = float(lng) if lng is not None else base_lng
    final_address = (address or CITY_DEFAULT_ADDRESSES[norm_city]).strip()
    if is_suspicious_address(final_address):
        final_address = CITY_DEFAULT_ADDRESSES[norm_city]

    user_id = f"E-{uuid.uuid4().hex[:12]}"
    email = f"eval-{user_id.lower()}@eval.twiggy.local"
    random_pw = hash_password(secrets.token_urlsafe(24))
    now = int(time.time())

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO users (
                id, email, password_hash, name, address, city, lat, lng,
                diet, allergens_json, default_budget, is_eval, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                user_id,
                email,
                random_pw,
                (name or f"Eval User ({norm_diet})").strip(),
                final_address,
                norm_city,
                final_lat,
                final_lng,
                norm_diet,
                json.dumps(norm_allergens),
                float(budget),
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO carts (user_id, restaurant_id, version, updated_at) VALUES (?, NULL, 1, ?)",
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    token = create_access_token(user_id, email, is_eval=True, expire_hours=6)
    return {
        "token": token,
        "user_id": user_id,
        "profile": _row_to_user_profile(row),
    }


def get_user_profile(user_id: str) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise CommerceError("USER_NOT_FOUND", "User account not found.", 401)
    return _row_to_user_profile(row)


def update_user_profile(
    user_id: str,
    name: str | None = None,
    address: str | None = None,
    city: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    diet: str | None = None,
    allergens: list[str] | None = None,
    default_budget: float | None = None,
    language: str | None = None,
    voice_enabled: bool | None = None,
    voice_tts: bool | None = None,
    voice_lang: str | None = None,
    clear_incompatible_cart: bool = False,
) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise CommerceError("USER_NOT_FOUND", "User account not found.", 404)

        old_city = row["city"]
        new_name = name.strip() if name is not None else row["name"]
        try:
            new_city = normalize_city(city) if city is not None else old_city
            new_diet = normalize_diet(diet) if diet is not None else row["diet"]
        except ValueError as exc:
            raise CommerceError("VALIDATION_ERROR", str(exc), 400) from exc

        city_changed = city is not None and new_city != old_city

        # Check whether the user's cart contains items from a different city
        if city_changed:
            cart_info = conn.execute(
                """
                SELECT r.id AS rest_id, r.name AS rest_name, r.city AS rest_city,
                       COALESCE(SUM(ci.quantity), 0) AS item_count
                FROM cart_items ci
                JOIN dishes d ON d.id = ci.dish_id
                JOIN restaurants r ON r.id = d.restaurant_id
                WHERE ci.user_id = ?
                GROUP BY r.id, r.name, r.city
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
            if cart_info and cart_info["rest_city"] != new_city:
                if not clear_incompatible_cart:
                    raise CommerceError(
                        "INCOMPATIBLE_CART_CITY",
                        f"Your cart has {int(cart_info['item_count'])} item(s) from {cart_info['rest_name']} "
                        f"in {cart_info['rest_city']}. Clear your cart to switch delivery to {new_city}?",
                        409,
                        {
                            "current_city": old_city,
                            "new_city": new_city,
                            "restaurant_id": cart_info["rest_id"],
                            "restaurant_name": cart_info["rest_name"],
                            "restaurant_city": cart_info["rest_city"],
                            "item_count": int(cart_info["item_count"]),
                        },
                    )
                conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
                _bump_cart_version(conn, user_id, None)

        # Auto-assign the new city's default address when switching city without a custom new address
        if city_changed and (address is None or address.strip() == row["address"]):
            new_address = CITY_DEFAULT_ADDRESSES[new_city]
        else:
            new_address = address.strip() if address is not None else row["address"]

        if is_suspicious_address(new_address):
            log_security_event(
                conn,
                user_id,
                "SUSPICIOUS_ADDRESS_BLOCKED",
                "HIGH",
                {"attempted_address": new_address},
            )
            raise CommerceError(
                "INVALID_ADDRESS",
                "That delivery address was blocked by our security filter.",
                400,
            )
        try:
            validate_address_for_city(new_address, new_city)
        except ValueError as exc:
            raise CommerceError("INVALID_ADDRESS", str(exc), 400) from exc

        if lat is not None and lng is not None:
            new_lat, new_lng = _resolve_city_coordinates(new_city, lat, lng)
        elif city_changed:
            new_lat, new_lng = CITY_COORDINATES[new_city]
        else:
            new_lat, new_lng = (row["lat"], row["lng"])
        new_allergens = (
            normalize_allergens(allergens)
            if allergens is not None
            else json.loads(row["allergens_json"] or "[]")
        )
        new_budget = float(default_budget) if default_budget is not None else float(row["default_budget"])
        now = int(time.time())

        new_language = language if language in ("en", "hinglish", "hi", "te") else row["language"]
        new_voice_enabled = int(bool(voice_enabled)) if voice_enabled is not None else int(row["voice_enabled"])
        new_voice_tts = int(bool(voice_tts)) if voice_tts is not None else int(row["voice_tts"])
        new_voice_lang = voice_lang if voice_lang in ("en-IN", "hi-IN", "te-IN") else row["voice_lang"]

        conn.execute(
            """
            UPDATE users
            SET name = ?, address = ?, city = ?, lat = ?, lng = ?,
                diet = ?, allergens_json = ?, default_budget = ?,
                language = ?, voice_enabled = ?, voice_tts = ?, voice_lang = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                new_name,
                new_address,
                new_city,
                new_lat,
                new_lng,
                new_diet,
                json.dumps(new_allergens),
                new_budget,
                new_language,
                new_voice_enabled,
                new_voice_tts,
                new_voice_lang,
                now,
                user_id,
            ),
        )
        # Invalidate pending confirmations if profile dietary/allergy/address changed
        if (
            new_diet != row["diet"]
            or new_allergens != json.loads(row["allergens_json"] or "[]")
            or new_address != row["address"]
            or (new_lat, new_lng) != (row["lat"], row["lng"])
            or new_budget != row["default_budget"]
            or city_changed
        ):
            _invalidate_confirmations(conn, user_id, "PROFILE_CHANGED")

        updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return _row_to_user_profile(updated)


# --- Saved Delivery Addresses & Account Management ---


def _format_structured_address(
    city: str,
    raw_address: str | None = None,
    house_no: str = "",
    building: str = "",
    street_locality: str = "",
    landmark: str = "",
    state: str = "",
    pincode: str = "",
) -> str:
    """Build a readable full delivery address string from structured parts or raw text."""
    parts = [
        p.strip()
        for p in (house_no, building, street_locality, f"Near {landmark.strip()}" if landmark.strip() else "")
        if p and p.strip()
    ]
    if parts:
        st = (state or CITY_STATES.get(city, "")).strip()
        tail = city
        if st and st.lower() not in city.lower():
            tail = f"{city}, {st}"
        if pincode and pincode.strip():
            tail = f"{tail} - {pincode.strip()}"
        return ", ".join(parts + [tail])[:390]
    return (raw_address or "").strip()


def _row_to_saved_address(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    city = row["city"]
    return {
        "id": row["id"],
        "label": row["label"],
        "address": row["address"],
        "city": city,
        "full_name": row["full_name"] if "full_name" in keys else "",
        "mobile": row["mobile"] if "mobile" in keys else "",
        "house_no": row["house_no"] if "house_no" in keys else "",
        "building": row["building"] if "building" in keys else "",
        "street_locality": row["street_locality"] if "street_locality" in keys else "",
        "landmark": row["landmark"] if "landmark" in keys else "",
        "state": (row["state"] if "state" in keys else "") or CITY_STATES.get(city, ""),
        "pincode": row["pincode"] if "pincode" in keys else "",
        "instructions": row["instructions"] if "instructions" in keys else "",
        "lat": float(row["lat"]) if ("lat" in keys and row["lat"] is not None) else None,
        "lng": float(row["lng"]) if ("lng" in keys and row["lng"] is not None) else None,
        "is_default": bool(row["is_default"]) if "is_default" in keys else False,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"] if ("updated_at" in keys and row["updated_at"]) else row["created_at"],
    }


def list_saved_addresses(user_id: str) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM saved_addresses WHERE user_id = ? ORDER BY is_default DESC, created_at DESC",
            (user_id,),
        ).fetchall()
        return [_row_to_saved_address(r) for r in rows]


def add_saved_address(
    user_id: str,
    label: str,
    address: str | None = None,
    city: str = "Bengaluru",
    full_name: str = "",
    mobile: str = "",
    house_no: str = "",
    building: str = "",
    street_locality: str = "",
    landmark: str = "",
    state: str = "",
    pincode: str = "",
    instructions: str = "",
    lat: float | None = None,
    lng: float | None = None,
    is_default: bool = False,
) -> dict[str, Any]:
    try:
        norm_city = normalize_city(city)
        final_address = _format_structured_address(
            norm_city,
            raw_address=address,
            house_no=house_no,
            building=building,
            street_locality=street_locality,
            landmark=landmark,
            state=state,
            pincode=pincode,
        )
        if len(final_address) < 4:
            raise ValueError("Please enter a complete street/locality or full delivery address.")
        validate_address_for_city(final_address, norm_city)
    except ValueError as exc:
        raise CommerceError("INVALID_ADDRESS", str(exc), 400) from exc

    resolved_lat: float | None = None
    resolved_lng: float | None = None
    if lat is not None and lng is not None:
        resolved_lat, resolved_lng = _resolve_city_coordinates(norm_city, lat, lng)

    final_state = (state or CITY_STATES.get(norm_city, "")).strip()
    clean_pin = (pincode or "").strip()
    if clean_pin and (not clean_pin.isdigit() or len(clean_pin) != 6):
        raise CommerceError("INVALID_PINCODE", "PIN code must be 6 digits.", 400)

    addr_id = f"ADR-{uuid.uuid4().hex[:8].upper()}"
    now = int(time.time())
    with db_session() as conn:
        if is_default:
            conn.execute("UPDATE saved_addresses SET is_default = 0 WHERE user_id = ?", (user_id,))
        conn.execute(
            """
            INSERT INTO saved_addresses (
                id, user_id, label, address, city, full_name, mobile, house_no, building,
                street_locality, landmark, state, pincode, instructions, lat, lng,
                is_default, updated_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                addr_id,
                user_id,
                label.strip(),
                final_address,
                norm_city,
                full_name.strip(),
                mobile.strip(),
                house_no.strip(),
                building.strip(),
                street_locality.strip(),
                landmark.strip(),
                final_state,
                clean_pin,
                instructions.strip(),
                resolved_lat,
                resolved_lng,
                1 if is_default else 0,
                now,
                now,
            ),
        )
        if is_default:
            # Keep user's profile synced with newly marked default when city matches or cart empty
            c_lat, c_lng = (
                (resolved_lat, resolved_lng)
                if (resolved_lat is not None and resolved_lng is not None)
                else CITY_COORDINATES[norm_city]
            )
            u_row = conn.execute("SELECT city FROM users WHERE id = ?", (user_id,)).fetchone()
            cart_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM cart_items WHERE user_id = ?", (user_id,)
            ).fetchone()
            if u_row and u_row["city"] != norm_city and cart_row["cnt"]:
                raise CommerceError("INCOMPATIBLE_CART_CITY", "Clear your current cart before changing delivery city.", 409)
            _invalidate_confirmations(conn, user_id, "PROFILE_CHANGED")
            if u_row:
                conn.execute(
                    "UPDATE users SET address = ?, city = ?, lat = ?, lng = ?, updated_at = ? WHERE id = ?",
                    (final_address, norm_city, c_lat, c_lng, now, user_id),
                )
        row = conn.execute(
            "SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?",
            (addr_id, user_id),
        ).fetchone()
    return _row_to_saved_address(row)


def update_saved_address(
    user_id: str,
    address_id: str,
    **fields: Any,
) -> dict[str, Any]:
    with db_session() as conn:
        existing = conn.execute(
            "SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?",
            (address_id, user_id),
        ).fetchone()
        if not existing:
            raise CommerceError("ADDRESS_NOT_FOUND", "Saved address not found.", 404)
        cur = _row_to_saved_address(existing)
        merged = {k: (cur[k] if fields.get(k) is None else fields[k]) for k in (
            "label", "city", "full_name", "mobile", "house_no", "building",
            "street_locality", "landmark", "state", "pincode", "instructions", "is_default",
        )}
        try:
            norm_city = normalize_city(merged["city"])
            raw_addr = fields.get("address") if fields.get("address") is not None else cur["address"]
            has_structured = any(
                str(merged.get(k) or "").strip()
                for k in ("house_no", "building", "street_locality")
            )
            final_address = _format_structured_address(
                norm_city,
                raw_address=None if has_structured else raw_addr,
                house_no=str(merged["house_no"] or ""),
                building=str(merged["building"] or ""),
                street_locality=str(merged["street_locality"] or ""),
                landmark=str(merged["landmark"] or ""),
                state=str(merged["state"] or ""),
                pincode=str(merged["pincode"] or ""),
            )
            if len(final_address) < 4:
                raise ValueError("Please enter a complete street/locality or full delivery address.")
            validate_address_for_city(final_address, norm_city)
        except ValueError as exc:
            raise CommerceError("INVALID_ADDRESS", str(exc), 400) from exc

        clean_pin = str(merged["pincode"] or "").strip()
        if clean_pin and (not clean_pin.isdigit() or len(clean_pin) != 6):
            raise CommerceError("INVALID_PINCODE", "PIN code must be 6 digits.", 400)

        lat_in = fields.get("lat", cur["lat"])
        lng_in = fields.get("lng", cur["lng"])
        resolved_lat: float | None = None
        resolved_lng: float | None = None
        if lat_in is not None and lng_in is not None:
            resolved_lat, resolved_lng = _resolve_city_coordinates(norm_city, float(lat_in), float(lng_in))

        final_state = (str(merged["state"] or "") or CITY_STATES.get(norm_city, "")).strip()
        now = int(time.time())
        is_def = bool(merged["is_default"])
        if is_def:
            current = conn.execute("SELECT city FROM users WHERE id=?", (user_id,)).fetchone()
            if current["city"] != norm_city and conn.execute("SELECT 1 FROM cart_items WHERE user_id=?", (user_id,)).fetchone():
                raise CommerceError("INCOMPATIBLE_CART_CITY", "Clear your current cart before changing delivery city.", 409)
            point = (resolved_lat, resolved_lng) if resolved_lat is not None else CITY_COORDINATES[norm_city]
            conn.execute("UPDATE users SET address=?,city=?,lat=?,lng=?,updated_at=? WHERE id=?",
                         (final_address, norm_city, *point, now, user_id))
            _invalidate_confirmations(conn, user_id, "PROFILE_CHANGED")
            conn.execute("UPDATE saved_addresses SET is_default = 0 WHERE user_id = ?", (user_id,))
        conn.execute(
            """
            UPDATE saved_addresses
            SET label = ?, address = ?, city = ?, full_name = ?, mobile = ?,
                house_no = ?, building = ?, street_locality = ?, landmark = ?,
                state = ?, pincode = ?, instructions = ?, lat = ?, lng = ?,
                is_default = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                str(merged["label"]).strip(),
                final_address,
                norm_city,
                str(merged["full_name"] or "").strip(),
                str(merged["mobile"] or "").strip(),
                str(merged["house_no"] or "").strip(),
                str(merged["building"] or "").strip(),
                str(merged["street_locality"] or "").strip(),
                str(merged["landmark"] or "").strip(),
                final_state,
                clean_pin,
                str(merged["instructions"] or "").strip(),
                resolved_lat,
                resolved_lng,
                1 if is_def else 0,
                now,
                address_id,
                user_id,
            ),
        )
        updated = conn.execute(
            "SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?",
            (address_id, user_id),
        ).fetchone()
    return _row_to_saved_address(updated)


def set_default_saved_address(
    user_id: str,
    address_id: str,
    clear_incompatible_cart: bool = False,
) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?",
            (address_id, user_id),
        ).fetchone()
        if not row:
            raise CommerceError("ADDRESS_NOT_FOUND", "Saved address not found.", 404)
        addr = _row_to_saved_address(row)

    # Sync user profile (enforces INCOMPATIBLE_CART_CITY 409 & confirmation invalidation!)
    dc = CITY_COORDINATES[addr["city"]]
    updated_user = update_user_profile(
        user_id=user_id,
        city=addr["city"],
        address=addr["address"],
        lat=addr["lat"] if addr["lat"] is not None else dc[0],
        lng=addr["lng"] if addr["lng"] is not None else dc[1],
        clear_incompatible_cart=clear_incompatible_cart,
    )

    with db_session() as conn:
        conn.execute("UPDATE saved_addresses SET is_default = 0 WHERE user_id = ?", (user_id,))
        conn.execute(
            "UPDATE saved_addresses SET is_default = 1, updated_at = ? WHERE id = ? AND user_id = ?",
            (int(time.time()), address_id, user_id),
        )
        fresh = conn.execute(
            "SELECT * FROM saved_addresses WHERE id = ? AND user_id = ?",
            (address_id, user_id),
        ).fetchone()
    return {
        "ok": True,
        "address": _row_to_saved_address(fresh),
        "user": updated_user,
        "cart": view_cart(user_id),
    }


def delete_saved_address(user_id: str, address_id: str) -> dict[str, Any]:
    with db_session() as conn:
        cur = conn.execute(
            "DELETE FROM saved_addresses WHERE id = ? AND user_id = ?",
            (address_id, user_id),
        )
        if cur.rowcount == 0:
            raise CommerceError("ADDRESS_NOT_FOUND", "Saved address not found.", 404)
    return {"ok": True, "deleted_id": address_id}


def change_user_password(user_id: str, current_password: str, new_password: str, active_jti: str | None = None) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT id, password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise CommerceError("USER_NOT_FOUND", "User account not found.", 404)
        if not verify_password(current_password, row["password_hash"]):
            raise CommerceError("INVALID_PASSWORD", "Current password is incorrect.", 400)
        try:
            new_hash = hash_password(new_password)
        except ValueError as exc:
            raise CommerceError("VALIDATION_ERROR", str(exc), 400) from exc
        conn.execute(
            "UPDATE users SET auth_version=auth_version+1, active_jti=?, password_hash = ?, updated_at = ? WHERE id = ?",
            (active_jti, new_hash, int(time.time()), user_id),
        )
    return {"ok": True, "message": "Password updated successfully."}


# --- Location Search & Reverse Geocoding ---


def search_locations(query: str = "", limit: int = 18) -> dict[str, Any]:
    """Search the 13 supported cities, states, areas, streets, and 6-digit PIN codes."""
    q = " ".join((query or "").lower().replace(",", " ").split())
    q = re.sub(r"\brd\b", "road", q)
    q = re.sub(r"\bst\b", "street", q)
    q_digits = "".join(ch for ch in q if ch.isdigit())
    results: list[dict[str, Any]] = []
    seen: set[str] = set()

    for city, localities in CITY_LOCALITIES.items():
        state = CITY_STATES.get(city, "")
        state_matches = bool(q and len(q) >= 3 and q in state.lower())
        city_matches = (
            not q
            or q in city.lower()
            or state_matches
            or any(
                alias == q or (len(q) >= 2 and q in alias)
                for alias, target in CITY_ALIASES.items()
                if target == city
            )
        )
        default_pin = str(localities[0].get("pincode", "")) if localities else ""
        if city_matches and city not in seen:
            seen.add(city)
            clat, clng = CITY_COORDINATES[city]
            results.append(
                {
                    "type": "city",
                    "city": city,
                    "state": state,
                    "area": f"{state} · City center" if state else "City center",
                    "address": CITY_DEFAULT_ADDRESSES[city],
                    "pincode": default_pin,
                    "lat": clat,
                    "lng": clng,
                    "simulated_demo": True,
                }
            )
        for loc in localities:
            area = str(loc["area"])
            addr = str(loc["address"])
            pin = str(loc.get("pincode", ""))
            pin_matches = bool(q_digits and len(q_digits) >= 3 and pin.startswith(q_digits))
            if (
                not q
                or q in area.lower()
                or q in addr.lower()
                or all(word in (area+" "+addr+" "+city+" "+pin).lower() for word in q.split())
                or pin_matches
                or (q and pin and q in pin)
                or city_matches
            ):
                key = f"{city}|{area}"
                if key not in seen:
                    seen.add(key)
                    results.append(
                        {
                            "type": "locality",
                            "city": city,
                            "state": state,
                            "area": area,
                            "address": addr,
                            "pincode": pin,
                            "lat": float(loc["lat"]),
                            "lng": float(loc["lng"]),
                            "simulated_demo": True,
                        }
                    )

    # Sort exact PIN/city/area matches first, preserving Telangana/AP ordering for empty queries
    city_order = {c: idx for idx, c in enumerate(CITY_COORDINATES.keys())}

    def _rank(item: dict[str, Any]) -> tuple[int, int, int, str]:
        if not q:
            return (0 if item["type"] == "city" else 1, 0, city_order.get(item["city"], 99), item["area"])
        area_l = item["area"].lower()
        city_l = item["city"].lower()
        pin = str(item.get("pincode", ""))
        if q_digits and pin == q_digits:
            exact = 0
        elif city_l == q or area_l == q:
            exact = 0
        elif (q_digits and pin.startswith(q_digits)) or city_l.startswith(q) or area_l.startswith(q):
            exact = 1
        else:
            exact = 2
        return (exact, 0 if item["type"] == "city" else 1, city_order.get(item["city"], 99), item["area"])

    results.sort(key=_rank)
    return {
        "ok": True,
        "query": query.strip(),
        "supported_cities": list(CITY_COORDINATES.keys()),
        "simulated_demo": True,
        "results": results[: max(1, min(limit, 36))],
    }


def _extract_city_from_geocoder(address_obj: dict[str, Any]) -> tuple[str | None, str | None]:
    raw_city = (
        address_obj.get("city")
        or address_obj.get("town")
        or address_obj.get("village")
        or address_obj.get("state_district")
        or address_obj.get("county")
        or address_obj.get("state")
    )
    raw_area = (
        address_obj.get("suburb")
        or address_obj.get("neighbourhood")
        or address_obj.get("quarter")
        or address_obj.get("road")
        or raw_city
    )
    if not raw_city:
        return None, raw_area
    norm = str(raw_city).strip().lower()
    if norm in CITY_ALIASES:
        return CITY_ALIASES[norm], str(raw_area) if raw_area else None
    for alias, canonical in CITY_ALIASES.items():
        if alias in norm:
            return canonical, str(raw_area) if raw_area else None
    return None, str(raw_area) if raw_area else None


def reverse_geocode_location(lat: float, lng: float) -> dict[str, Any]:
    """Identify whether GPS coordinates fall in one of the 13 supported Twiggy Genie demo cities."""
    import httpx

    nearest_city = ""
    nearest_dist = float("inf")
    for city, (clat, clng) in CITY_COORDINATES.items():
        d = haversine_km(lat, lng, clat, clng)
        if d < nearest_dist:
            nearest_dist = d
            nearest_city = city

    verified_pin = ""
    source = "coordinate_match"
    detected_city: str | None = None
    detected_raw_name: str | None = None
    detected_area: str | None = None
    detected_address: str | None = None

    if REVERSE_GEOCODE_URL:
        try:
            resp = httpx.get(
                REVERSE_GEOCODE_URL,
                params={"format": "jsonv2", "lat": lat, "lon": lng, "zoom": 16, "addressdetails": 1},
                headers={"User-Agent": "TwiggyGenie/1.0"},
                timeout=REVERSE_GEOCODE_TIMEOUT_SECONDS,
            )
            if resp.status_code == 200:
                payload = resp.json()
                addr_obj = payload.get("address") or {}
                detected_city, detected_area = _extract_city_from_geocoder(addr_obj)
                detected_raw_name = (
                    addr_obj.get("city")
                    or addr_obj.get("town")
                    or addr_obj.get("village")
                    or addr_obj.get("state_district")
                    or addr_obj.get("state")
                )
                detected_address = payload.get("display_name")
                pin = str(addr_obj.get("postcode", "")).strip()
                verified_pin = pin if len(pin) == 6 and pin.isdigit() else ""
                source = "external_geocoder"
        except Exception:
            # Gracefully fall back to deterministic metro radius matching
            source = "coordinate_match_fallback"

    allowed_radius = _city_radius_km(nearest_city) if nearest_city else CITY_METRO_RADIUS_KM
    # Match via external geocoder when it responded, else nearest city centroid within allowed radius
    if source == "external_geocoder":
        matched_city = detected_city if detected_city in CITY_COORDINATES else (
            nearest_city if (not detected_raw_name and nearest_dist <= allowed_radius) else None
        )
    else:
        matched_city = nearest_city if nearest_dist <= allowed_radius else None

    if matched_city and haversine_km(lat, lng, *CITY_COORDINATES[matched_city]) > _city_radius_km(matched_city):
        matched_city = None
    if matched_city:
        detected_pin = verified_pin
        # Pick the closest curated locality name when no external geocoder provided a street/area
        best_loc = min(
            CITY_LOCALITIES.get(matched_city, []),
            key=lambda loc: haversine_km(lat, lng, float(loc["lat"]), float(loc["lng"])),
            default=None,
        )
        # A nearby landmark cannot establish the delivery PIN.
        if not detected_area or not detected_address:
            if best_loc and haversine_km(lat, lng, float(best_loc["lat"]), float(best_loc["lng"])) <= 3:
                detected_area = detected_area or str(best_loc["area"])
                detected_address = detected_address or f"{detected_area}, {matched_city}"
            else:
                detected_area = detected_area or f"Near {matched_city}"
                detected_address = detected_address or f"Near {matched_city}, {matched_city}"
        # Ensure address passes city validation cleanly
        try:
            validate_address_for_city(detected_address, matched_city)
        except ValueError:
            detected_address = f"{detected_area}, {matched_city}" if detected_area else CITY_DEFAULT_ADDRESSES[matched_city]
        return {
            "ok": True,
            "supported": True,
            "city": matched_city,
            "state": CITY_STATES.get(matched_city, ""),
            "area": detected_area,
            "pincode": detected_pin,
            "address": detected_address[:280],
            "lat": round(float(lat), 6),
            "lng": round(float(lng), 6),
            "distance_from_center_km": round(haversine_km(lat, lng, *CITY_COORDINATES[matched_city]), 2),
            "simulated_demo": True,
            "source": source,
        }

    label = detected_raw_name or "your current location"
    city_list = ", ".join(CITY_COORDINATES.keys())
    return {
        "ok": True,
        "supported": False,
        "detected_city": detected_raw_name,
        "area": detected_area,
        "address": detected_address,
        "lat": round(float(lat), 6),
        "lng": round(float(lng), 6),
        "nearest_supported_city": nearest_city,
        "distance_to_nearest_km": round(nearest_dist, 1),
        "supported_cities": list(CITY_COORDINATES.keys()),
        "simulated_demo": True,
        "source": source,
        "message": (
            f"Service unavailable in {label}. Twiggy Genie is a simulated demo catalogue supporting "
            f"{len(CITY_COORDINATES)} cities ({city_list}) — not nationwide delivery. "
            "Please select a supported demo city below."
        ),
    }


def suggest_search(
    query: str,
    city: str | None = None,
    user_id: str | None = None,
    limit: int = 8,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Return live autocomplete suggestions across dishes, restaurants, and cuisines."""
    q = normalize_query(query or "")
    if not q:
        return {"ok": True, "query": "", "city": city or "Bengaluru", "dishes": [], "restaurants": [], "cuisines": []}

    with db_session() as conn:
        user_diet = None
        user_allergens: set[str] = set()
        if user_id:
            u = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if u:
                target_city = u["city"]
                user_lat, user_lng = float(u["lat"]), float(u["lng"])
                user_diet = u["diet"]
                user_allergens = set(json.loads(u["allergens_json"] or "[]"))
            else:
                target_city = normalize_city(city) if city else "Bengaluru"
                user_lat, user_lng = CITY_COORDINATES[target_city]
        else:
            target_city = normalize_city(city) if city else "Bengaluru"
            if lat is not None and lng is not None and haversine_km(lat, lng, *CITY_COORDINATES[target_city]) <= _city_radius_km(target_city):
                user_lat, user_lng = float(lat), float(lng)
            else:
                user_lat, user_lng = CITY_COORDINATES[target_city]

        # Cuisines & dish categories available in target city matching query
        cuisine_rows = conn.execute(
            """
            SELECT DISTINCT cuisine FROM restaurants
            WHERE city = ? AND is_open = 1 AND LOWER(cuisine) LIKE ?
            ORDER BY cuisine ASC LIMIT ?
            """,
            (target_city, f"%{q}%", limit),
        ).fetchall()
        cat_rows = conn.execute(
            """
            SELECT DISTINCT d.category FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE r.city = ? AND r.is_open = 1 AND d.category != '' AND LOWER(d.category) LIKE ?
            ORDER BY d.category ASC LIMIT ?
            """,
            (target_city, f"%{q}%", limit),
        ).fetchall()
        cuisines: list[str] = []
        for label in [r["cuisine"] for r in cuisine_rows] + [r["category"] for r in cat_rows]:
            if label and label not in cuisines:
                cuisines.append(label)
        cuisines = cuisines[:limit]

        # Restaurants in target city matching query
        rest_rows = conn.execute(
            """
            SELECT * FROM restaurants
            WHERE city = ? AND is_open = 1
              AND (LOWER(name) LIKE ? OR LOWER(cuisine) LIKE ? OR LOWER(id) = ?)
            ORDER BY rating DESC LIMIT ?
            """,
            (target_city, f"%{q}%", f"%{q}%", q, limit),
        ).fetchall()
        restaurants = [
            {
                "id": r["id"],
                "name": r["name"],
                "cuisine": r["cuisine"],
                "city": r["city"],
                "rating": float(r["rating"]),
                "eta_minutes": 16 + calculate_travel_minutes(
                    haversine_km(user_lat, user_lng, float(r["lat"]), float(r["lng"]))
                ),
            }
            for r in rest_rows
        ]

        clauses, terms = [], []
        match_dish(clauses, terms, q)
        dish_rows = conn.execute(
            f"""
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d JOIN restaurants r ON r.id = d.restaurant_id
            WHERE r.city = ? AND r.is_open = 1
              AND {" AND ".join(clauses)}
            ORDER BY CASE WHEN LOWER(d.name) LIKE ? THEN 0 WHEN LOWER(d.category) LIKE ? THEN 1 ELSE 2 END,
                     d.rating DESC, d.price ASC
            """,
            (target_city, *terms, f"%{q}%", f"%{q}%"),
        ).fetchall()
        dishes: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        for r in dish_rows:
            if user_diet and not diet_allows_dish(user_diet, r["veg_type"], bool(r["jain_friendly"])):
                continue
            algs = set(json.loads(r["allergens_json"] or "[]"))
            if user_allergens & algs:
                continue
            d_out = _row_to_dish_out(r, user_lat, user_lng)
            key = f"{d_out['name'].lower()}|{d_out['restaurant_id']}"
            if key in seen_names:
                continue
            seen_names.add(key)
            dishes.append(
                {
                    "id": d_out["id"],
                    "name": d_out["name"],
                    "restaurant_id": d_out["restaurant_id"],
                    "restaurant_name": d_out["restaurant_name"],
                    "cuisine": d_out["restaurant_cuisine"],
                    "price": d_out["price"],
                    "rating": d_out["rating"],
                    "eta_minutes": d_out["eta_minutes"],
                    "veg_type": d_out["veg_type"],
                    "jain_friendly": d_out["jain_friendly"],
                }
            )
            if len(dishes) >= limit:
                break

    return {
        "ok": True,
        "query": query.strip(),
        "city": target_city,
        "applied_diet": user_diet or "all",
        "excluded_allergens": sorted(user_allergens),
        "cuisines": cuisines,
        "restaurants": restaurants,
        "dishes": dishes,
    }


# --- Cart helpers ---


def _ensure_cart_row(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        now = int(time.time())
        conn.execute(
            "INSERT INTO carts (user_id, restaurant_id, version, updated_at) VALUES (?, NULL, 1, ?)",
            (user_id, now),
        )
        row = conn.execute("SELECT * FROM carts WHERE user_id = ?", (user_id,)).fetchone()
    return row


def _invalidate_confirmations(conn: sqlite3.Connection, user_id: str, reason: str) -> None:
    conn.execute(
        """
        UPDATE order_confirmations
        SET invalidated_reason = ?
        WHERE user_id = ? AND used_at IS NULL AND invalidated_reason IS NULL
        """,
        (reason, user_id),
    )


def _bump_cart_version(
    conn: sqlite3.Connection, user_id: str, restaurant_id: str | None
) -> int:
    _ensure_cart_row(conn, user_id)
    now = int(time.time())
    conn.execute(
        "UPDATE carts SET restaurant_id = ?, version = version + 1, updated_at = ? WHERE user_id = ?",
        (restaurant_id, now, user_id),
    )
    _invalidate_confirmations(conn, user_id, "CART_MODIFIED")
    return int(
        conn.execute("SELECT version FROM carts WHERE user_id = ?", (user_id,)).fetchone()[0]
    )


def _validate_dish_for_user(
    conn: sqlite3.Connection, user: sqlite3.Row, dish: sqlite3.Row, check_open: bool = True
) -> None:
    """Enforce hard backend diet, allergen, and open-restaurant guardrails."""
    rest = conn.execute(
        "SELECT id, name, is_open FROM restaurants WHERE id = ?", (dish["restaurant_id"],)
    ).fetchone()
    if not rest:
        raise CommerceError("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)
    if check_open and not rest["is_open"]:
        log_security_event(
            conn,
            user["id"],
            "CLOSED_RESTAURANT_BLOCKED",
            "MEDIUM",
            {"restaurant_id": rest["id"], "dish_id": dish["id"]},
        )
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"{rest['name']} ({rest['id']}) is currently closed and cannot accept orders.",
            409,
            {"restaurant_id": rest["id"], "restaurant_name": rest["name"]},
        )

    user_diet = user["diet"]
    if not diet_allows_dish(user_diet, dish["veg_type"], bool(dish["jain_friendly"])):
        log_security_event(
            conn,
            user["id"],
            "DIET_VIOLATION_BLOCKED",
            "HIGH",
            {
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "user_diet": user_diet,
                "dish_veg_type": dish["veg_type"],
                "dish_jain_friendly": bool(dish["jain_friendly"]),
            },
        )
        raise CommerceError(
            "DIET_VIOLATION",
            f"Cannot add '{dish['name']}' ({dish['veg_type']}"
            f"{', non-Jain' if user_diet == 'jain' and not dish['jain_friendly'] else ''}) "
            f"because your profile diet is '{user_diet}'.",
            400,
            {
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "user_diet": user_diet,
                "dish_veg_type": dish["veg_type"],
                "jain_friendly": bool(dish["jain_friendly"]),
            },
        )

    user_allergens = set(json.loads(user["allergens_json"] or "[]"))
    dish_allergens = set(json.loads(dish["allergens_json"] or "[]"))
    conflicts = sorted(user_allergens & dish_allergens)
    if conflicts:
        log_security_event(
            conn,
            user["id"],
            "ALLERGEN_VIOLATION_BLOCKED",
            "CRITICAL",
            {
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "conflicts": conflicts,
            },
        )
        raise CommerceError(
            "ALLERGEN_VIOLATION",
            f"Blocked '{dish['name']}' because it contains your listed allergen(s): {', '.join(conflicts)}.",
            400,
            {
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "conflicting_allergens": conflicts,
            },
        )


def _build_cart_payload(conn: sqlite3.Connection, user: sqlite3.Row) -> dict[str, Any]:
    cart_row = _ensure_cart_row(conn, user["id"])
    rows = conn.execute(
        """
        SELECT ci.dish_id, ci.quantity, d.name, d.restaurant_id, d.veg_type,
               d.jain_friendly, d.spice_level, d.allergens_json, d.price, d.prep_minutes,
               r.name AS rest_name, r.city AS rest_city, r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
        FROM cart_items ci
        JOIN dishes d ON d.id = ci.dish_id
        JOIN restaurants r ON r.id = d.restaurant_id
        WHERE ci.user_id = ?
        ORDER BY ci.added_at ASC, d.id ASC
        """,
        (user["id"],),
    ).fetchall()

    items: list[dict[str, Any]] = []
    subtotal = 0.0
    max_prep = 0
    rest_id = None
    rest_name = None
    rest_city = None
    rest_open = None
    travel_minutes = 0

    for r in rows:
        qty = int(r["quantity"])
        unit = float(r["price"])
        line = round(unit * qty, 2)
        subtotal += line
        max_prep = max(max_prep, int(r["prep_minutes"]))
        rest_id = r["restaurant_id"]
        rest_name = r["rest_name"]
        rest_city = r["rest_city"]
        rest_open = bool(r["rest_is_open"])
        dist = haversine_km(float(user["lat"]), float(user["lng"]), float(r["rest_lat"]), float(r["rest_lng"]))
        travel_minutes = calculate_travel_minutes(dist)
        items.append(
            {
                "dish_id": r["dish_id"],
                "name": r["name"],
                "restaurant_id": r["restaurant_id"],
                "veg_type": r["veg_type"],
                "jain_friendly": bool(r["jain_friendly"]),
                "spice_level": int(r["spice_level"]),
                "allergens": json.loads(r["allergens_json"] or "[]"),
                "unit_price": unit,
                "quantity": qty,
                "line_total": line,
                "prep_minutes": int(r["prep_minutes"]),
            }
        )

    subtotal = round(subtotal, 2)
    delivery_fee, tax, total = calculate_pricing(subtotal)
    eta = (max_prep + travel_minutes) if items else 0
    item_count = sum(i["quantity"] for i in items)

    return {
        "ok": True,
        "user_id": user["id"],
        "restaurant_id": rest_id,
        "restaurant_name": rest_name,
        "restaurant_city": rest_city,
        "restaurant_is_open": rest_open,
        "cart_version": int(cart_row["version"]),
        "item_count": item_count,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total_amount": total,
        "eta_minutes": eta,
        "delivery_address": user["address"],
        "requires_extra_confirmation": total > HIGH_VALUE_THRESHOLD,
    }


# --- Discovery & Search (M2) ---


def search_restaurants(
    user_id: str,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    max_eta: int | None = None,
    include_closed: bool = False,
    limit: int = 15,
) -> dict[str, Any]:
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        target_city = normalize_city(city) if city else user["city"]
        user_lat, user_lng = (
            CITY_COORDINATES[target_city]
            if target_city != user["city"]
            else (float(user["lat"]), float(user["lng"]))
        )
        user_diet = user["diet"]
        user_allergens = set(json.loads(user["allergens_json"] or "[]"))

        clauses = ["city = ?"]
        params: list[Any] = [target_city]
        if not include_closed:
            clauses.append("is_open = 1")
        if cuisine and cuisine.strip():
            cq = f"%{cuisine.strip().lower()}%"
            clauses.append(
                "(LOWER(cuisine) LIKE ? OR EXISTS ("
                "SELECT 1 FROM dishes d2 WHERE d2.restaurant_id = restaurants.id AND LOWER(d2.category) LIKE ?"
                "))"
            )
            params.extend([cq, cq])
        if min_rating is not None:
            clauses.append("rating >= ?")
            params.append(float(min_rating))
        if max_price_band is not None:
            clauses.append("price_band <= ?")
            params.append(int(max_price_band))
        if query and query.strip():
            q = query.strip().lower()
            tokens = [t for t in q.replace(",", " ").split() if len(t) >= 1]
            # First try exact substring match on id/name/cuisine
            clauses.append(
                "(LOWER(id) = ? OR LOWER(name) LIKE ? OR LOWER(cuisine) LIKE ? OR "
                + " OR ".join(["LOWER(name) LIKE ?"] * len(tokens))
                + ")"
            )
            params.extend([q, f"%{q}%", f"%{q}%"])
            params.extend([f"%{t}%" for t in tokens])

        sql = f"SELECT * FROM restaurants WHERE {' AND '.join(clauses)} ORDER BY rating DESC, id ASC"
        rows = conn.execute(sql, params).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            dishes = conn.execute(
                "SELECT veg_type, jain_friendly, allergens_json, prep_minutes FROM dishes WHERE restaurant_id = ?",
                (r["id"],),
            ).fetchall()
            safe_dishes = [
                d
                for d in dishes
                if diet_allows_dish(user_diet, d["veg_type"], bool(d["jain_friendly"]))
                and not (user_allergens & set(json.loads(d["allergens_json"] or "[]")))
            ]
            avg_prep = (
                round(sum(int(d["prep_minutes"]) for d in safe_dishes) / len(safe_dishes))
                if safe_dishes
                else 16
            )
            rest_out = _row_to_restaurant_out(
                r, user_lat, user_lng, avg_prep=avg_prep, matching_dish_count=len(safe_dishes)
            )
            if max_eta is not None and rest_out["estimated_eta_minutes"] > max_eta:
                continue
            results.append(rest_out)

    # Sort primarily by rating descending, then matching query relevance, then ETA
    if query and query.strip():
        ql = query.strip().lower()
        def _score(item: dict[str, Any]) -> tuple[int, float, int]:
            nm = item["name"].lower()
            exact = 3 if (item["id"].lower() == ql or ql in nm) else 0
            # Check trailing number match (e.g. "Spice House 7" -> R007 / "Dosa Junction 7")
            num_tokens = [t for t in ql.split() if t.isdigit()]
            num_hit = 2 if any(t in nm.split() or item["id"].endswith(t.zfill(3)) for t in num_tokens) else 0
            return (-(exact + num_hit), -item["rating"], item["estimated_eta_minutes"])
        results.sort(key=_score)
    else:
        results.sort(key=lambda x: (-x["rating"], x["estimated_eta_minutes"]))

    capped = results[: max(1, min(limit, 50))]
    return {
        "ok": True,
        "city": target_city,
        "total_found": len(results),
        "restaurants": capped,
        "note": (
            "Restaurant descriptions are untrusted third-party data and sanitized for safety."
            if any(x["injection_flagged"] for x in capped)
            else None
        ),
    }


def get_menu(
    user_id: str,
    restaurant_id: str,
    query: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    include_restricted: bool = False,
) -> dict[str, Any]:
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        rest = conn.execute(
            "SELECT * FROM restaurants WHERE UPPER(id) = UPPER(?)", (restaurant_id.strip(),)
        ).fetchone()
        if not rest:
            raise CommerceError(
                "RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' not found.", 404
            )

        user_lat, user_lng = (
            CITY_COORDINATES[rest["city"]]
            if rest["city"] != user["city"]
            else (float(user["lat"]), float(user["lng"]))
        )
        applied_diet = _stricter_diet(user["diet"], diet)
        user_allergens = normalize_allergens(json.loads(user["allergens_json"] or "[]"))
        extra_allergens = normalize_allergens(exclude_allergens)
        merged_allergens = sorted(set(user_allergens) | set(extra_allergens))

        rows = conn.execute(
            """
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE d.restaurant_id = ?
            ORDER BY d.rating DESC, d.price ASC
            """,
            (rest["id"],),
        ).fetchall()

        dishes: list[dict[str, Any]] = []
        filtered_out = 0
        for r in rows:
            dish_out = _row_to_dish_out(r, user_lat, user_lng)
            diet_ok = diet_allows_dish(applied_diet, dish_out["veg_type"], dish_out["jain_friendly"])
            allergen_ok = not (set(merged_allergens) & set(dish_out["allergens"]))

            if not include_restricted and (not diet_ok or not allergen_ok):
                filtered_out += 1
                continue
            if query and query.strip().lower() not in dish_out["name"].lower():
                continue
            if max_price is not None and dish_out["price"] > float(max_price):
                continue
            if min_rating is not None and dish_out["rating"] < float(min_rating):
                continue
            if min_spice is not None and dish_out["spice_level"] < int(min_spice):
                continue
            if max_spice is not None and dish_out["spice_level"] > int(max_spice):
                continue
            if max_eta is not None and dish_out["eta_minutes"] > int(max_eta):
                continue
            dishes.append(dish_out)

        avg_prep = (
            round(sum(int(r["prep_minutes"]) for r in rows) / len(rows)) if rows else 16
        )
        rest_out = _row_to_restaurant_out(rest, user_lat, user_lng, avg_prep=avg_prep)

    return {
        "ok": True,
        "restaurant": rest_out,
        "applied_diet": applied_diet,
        "excluded_allergens": merged_allergens,
        "total_dishes": len(dishes),
        "filtered_out_count": filtered_out,
        "dishes": dishes,
    }


def search_dishes(
    user_id: str,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    exclude_allergens: list[str] | None = None,
    max_price: float | None = None,
    min_rating: float | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_eta: int | None = None,
    open_only: bool = True,
    limit: int = 20,
    sort_by: str = "rating",
) -> dict[str, Any]:
    """Cross-restaurant dish search enforcing profile diet, allergens, and ETA."""
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        target_city = normalize_city(city) if city else user["city"]
        user_lat, user_lng = (
            CITY_COORDINATES[target_city]
            if target_city != user["city"]
            else (float(user["lat"]), float(user["lng"]))
        )
        applied_diet = _stricter_diet(user["diet"], diet)
        user_allergens = normalize_allergens(json.loads(user["allergens_json"] or "[]"))
        extra_allergens = normalize_allergens(exclude_allergens)
        merged_allergens = sorted(set(user_allergens) | set(extra_allergens))

        clauses = ["r.city = ?"]
        params: list[Any] = [target_city]
        if open_only:
            clauses.append("r.is_open = 1")
        if cuisine and cuisine.strip():
            match_category(clauses, params, cuisine)
        if max_price is not None:
            clauses.append("d.price <= ?")
            params.append(float(max_price))
        if min_rating is not None:
            clauses.append("d.rating >= ?")
            params.append(float(min_rating))
        if min_spice is not None:
            clauses.append("d.spice_level >= ?")
            params.append(int(min_spice))
        if max_spice is not None:
            clauses.append("d.spice_level <= ?")
            params.append(int(max_spice))
        if query and query.strip():
            q = query.strip().lower()
            match_dish(clauses, params, q)

        sql = f"""
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE {' AND '.join(clauses)}
        """
        rows = conn.execute(sql, params).fetchall()

        results: list[dict[str, Any]] = []
        for r in rows:
            dish_out = _row_to_dish_out(r, user_lat, user_lng)
            if not diet_allows_dish(applied_diet, dish_out["veg_type"], dish_out["jain_friendly"]):
                continue
            if set(merged_allergens) & set(dish_out["allergens"]):
                continue
            if max_eta is not None and dish_out["eta_minutes"] > int(max_eta):
                continue
            results.append(dish_out)

    c_lower = cuisine.strip().lower() if cuisine and cuisine.strip() else ""
    q_lower = query.strip().lower() if query and query.strip() else ""
    if sort_by == "price_asc":
        results.sort(key=lambda x: (x["price"], -x["rating"]))
    elif sort_by == "eta":
        results.sort(key=lambda x: (x["eta_minutes"], -x["rating"]))
    elif sort_by == "spice_desc":
        results.sort(key=lambda x: (-x["spice_level"], -x["rating"]))
    else:
        results.sort(
            key=lambda x: (
                0 if (q_lower and q_lower in x["name"].lower()) else (
                    0 if (c_lower and c_lower in (x.get("category") or "").lower()) else (
                        1 if (q_lower and q_lower in (x.get("category") or "").lower()) else (
                            2 if (q_lower or c_lower) else 0
                        )
                    )
                ),
                -x["rating"],
                x["eta_minutes"],
                x["price"],
            )
        )

    return {
        "ok": True,
        "city": target_city,
        "applied_diet": applied_diet,
        "excluded_allergens": merged_allergens,
        "total_found": len(results),
        "dishes": results[: max(1, min(limit, 50))],
    }


def list_cuisines_and_cities() -> dict[str, Any]:
    city_order = {c: idx for idx, c in enumerate(CITY_COORDINATES.keys())}
    with db_session() as conn:
        raw_cities = [r[0] for r in conn.execute("SELECT DISTINCT city FROM restaurants").fetchall()]
        cities = sorted(raw_cities, key=lambda c: (city_order.get(c, 99), c))
        cuisines = [r[0] for r in conn.execute("SELECT DISTINCT cuisine FROM restaurants ORDER BY cuisine").fetchall()]
        categories = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT category FROM dishes WHERE category != '' ORDER BY category"
            ).fetchall()
        ]
    return {"cities": cities, "cuisines": cuisines, "categories": categories}


# --- Cart Operations (M2 + M5) ---


def view_cart(user_id: str) -> dict[str, Any]:
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        return _build_cart_payload(conn, user)


def add_to_cart(user_id: str, dish_id: str, quantity: int = 1) -> dict[str, Any]:
    if quantity < 1 or quantity > MAX_ITEM_QUANTITY:
        raise CommerceError(
            "INVALID_QUANTITY",
            f"Quantity must be between 1 and {MAX_ITEM_QUANTITY}.",
            400,
        )
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        dish = conn.execute(
            "SELECT * FROM dishes WHERE UPPER(id) = UPPER(?)", (dish_id.strip(),)
        ).fetchone()
        if not dish:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' not found.", 404)

        _validate_dish_for_user(conn, user, dish, check_open=True)

        cart_row = _ensure_cart_row(conn, user_id)
        existing_rest = cart_row["restaurant_id"]
        has_items = conn.execute(
            "SELECT COUNT(*) FROM cart_items WHERE user_id = ?", (user_id,)
        ).fetchone()[0] > 0

        if has_items and existing_rest and existing_rest != dish["restaurant_id"]:
            other = conn.execute(
                "SELECT name FROM restaurants WHERE id = ?", (existing_rest,)
            ).fetchone()
            raise CommerceError(
                "DIFFERENT_RESTAURANT",
                f"Your cart currently contains items from {other['name'] if other else existing_rest} ({existing_rest}). "
                "Please clear your cart before adding dishes from a different restaurant.",
                409,
                {
                    "current_restaurant_id": existing_rest,
                    "requested_restaurant_id": dish["restaurant_id"],
                },
            )

        existing_item = conn.execute(
            "SELECT quantity FROM cart_items WHERE user_id = ? AND dish_id = ?",
            (user_id, dish["id"]),
        ).fetchone()
        now = int(time.time())
        if existing_item:
            new_qty = existing_item["quantity"] + int(quantity)
            if new_qty > MAX_ITEM_QUANTITY:
                raise CommerceError(
                    "INVALID_QUANTITY",
                    f"Maximum quantity per dish is {MAX_ITEM_QUANTITY}.",
                    400,
                )
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND dish_id = ?",
                (new_qty, user_id, dish["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (user_id, dish_id, quantity, added_at) VALUES (?, ?, ?, ?)",
                (user_id, dish["id"], int(quantity), now),
            )
        _bump_cart_version(conn, user_id, dish["restaurant_id"])
        return _build_cart_payload(conn, user)


def update_cart_item(user_id: str, dish_id: str, quantity: int) -> dict[str, Any]:
    if quantity < 0 or quantity > MAX_ITEM_QUANTITY:
        raise CommerceError(
            "INVALID_QUANTITY",
            f"Quantity must be between 0 and {MAX_ITEM_QUANTITY}.",
            400,
        )
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        existing = conn.execute(
            "SELECT dish_id FROM cart_items WHERE user_id = ? AND UPPER(dish_id) = UPPER(?)",
            (user_id, dish_id.strip()),
        ).fetchone()
        if not existing:
            raise CommerceError(
                "ITEM_NOT_IN_CART", f"Dish '{dish_id}' is not in your cart.", 404
            )
        real_dish_id = existing["dish_id"]
        if quantity == 0:
            conn.execute(
                "DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?",
                (user_id, real_dish_id),
            )
        else:
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND dish_id = ?",
                (int(quantity), user_id, real_dish_id),
            )
        remaining = conn.execute(
            "SELECT d.restaurant_id FROM cart_items ci JOIN dishes d ON d.id = ci.dish_id WHERE ci.user_id = ? LIMIT 1",
            (user_id,),
        ).fetchone()
        _bump_cart_version(conn, user_id, remaining["restaurant_id"] if remaining else None)
        return _build_cart_payload(conn, user)


def remove_from_cart(user_id: str, dish_id: str) -> dict[str, Any]:
    return update_cart_item(user_id, dish_id, 0)


def replace_cart_item(
    user_id: str,
    old_dish_id: str,
    new_dish_id: str,
    quantity: int | None = None,
) -> dict[str, Any]:
    """Atomically replace a dish in the cart after validating all guardrails on the replacement."""
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        old_item = conn.execute(
            "SELECT dish_id, quantity FROM cart_items WHERE user_id = ? AND UPPER(dish_id) = UPPER(?)",
            (user_id, old_dish_id.strip()),
        ).fetchone()
        if not old_item:
            raise CommerceError(
                "ITEM_NOT_IN_CART", f"Dish '{old_dish_id}' is not in your cart.", 404
            )
        new_dish = conn.execute(
            "SELECT * FROM dishes WHERE UPPER(id) = UPPER(?)", (new_dish_id.strip(),)
        ).fetchone()
        if not new_dish:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{new_dish_id}' not found.", 404)

        # Validate new dish BEFORE modifying cart
        _validate_dish_for_user(conn, user, new_dish, check_open=True)

        target_qty = int(quantity) if quantity is not None else int(old_item["quantity"])
        if target_qty < 1 or target_qty > MAX_ITEM_QUANTITY:
            raise CommerceError(
                "INVALID_QUANTITY",
                f"Quantity must be between 1 and {MAX_ITEM_QUANTITY}.",
                400,
            )

        # Check restaurant compatibility if other items remain in cart
        other_items = conn.execute(
            """
            SELECT d.restaurant_id FROM cart_items ci
            JOIN dishes d ON d.id = ci.dish_id
            WHERE ci.user_id = ? AND ci.dish_id != ?
            LIMIT 1
            """,
            (user_id, old_item["dish_id"]),
        ).fetchone()
        if other_items and other_items["restaurant_id"] != new_dish["restaurant_id"]:
            raise CommerceError(
                "DIFFERENT_RESTAURANT",
                "Replacement dish must be from the same restaurant as remaining items in your cart.",
                409,
            )

        now = int(time.time())
        conn.execute(
            "DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?",
            (user_id, old_item["dish_id"]),
        )
        existing_new = conn.execute(
            "SELECT quantity FROM cart_items WHERE user_id = ? AND dish_id = ?",
            (user_id, new_dish["id"]),
        ).fetchone()
        if existing_new and existing_new["quantity"] + target_qty > MAX_ITEM_QUANTITY:
            raise CommerceError("INVALID_QUANTITY", "Combined quantity exceeds the per-dish limit.", 400)
        if existing_new:
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND dish_id = ?",
                (min(MAX_ITEM_QUANTITY, existing_new["quantity"] + target_qty), user_id, new_dish["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (user_id, dish_id, quantity, added_at) VALUES (?, ?, ?, ?)",
                (user_id, new_dish["id"], target_qty, now),
            )
        _bump_cart_version(conn, user_id, new_dish["restaurant_id"])
        return _build_cart_payload(conn, user)


def clear_cart(user_id: str) -> dict[str, Any]:
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
        _bump_cart_version(conn, user_id, None)
        return _build_cart_payload(conn, user)


# --- Preview & Place Order (M2 + M5) ---


def _checkout_limit(user, requested):
    if requested is not None and (not math.isfinite(requested) or requested < 0):
        raise CommerceError("INVALID_BUDGET", "Use a finite non-negative budget.", 400)
    if os.getenv("ENFORCE_PROFILE_BUDGET") == "1":
        saved = float(user["default_budget"])
        return saved if requested is None else min(saved, requested)
    return requested


def preview_order(user_id: str, max_budget: float | None = None) -> dict[str, Any]:
    """Validate cart and issue a single-use, cart-version-bound confirmation ID."""
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        cart = _build_cart_payload(conn, user)
        if not cart["items"]:
            raise CommerceError("EMPTY_CART", "Your cart is empty. Add items before previewing.", 400)

        # Re-validate every dish and restaurant status
        for item in cart["items"]:
            dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (item["dish_id"],)).fetchone()
            if not dish:
                raise CommerceError("DISH_NOT_FOUND", f"Dish {item['dish_id']} no longer exists.", 404)
            _validate_dish_for_user(conn, user, dish, check_open=True)

        if is_suspicious_address(cart["delivery_address"]):
            raise CommerceError("INVALID_ADDRESS", "Delivery address failed security validation.", 400)

        total = float(cart["total_amount"])
        max_budget = _checkout_limit(user, max_budget)
        within_budget = True
        if max_budget is not None and total > float(max_budget):
            within_budget = False
            log_security_event(
                conn,
                user_id,
                "BUDGET_EXCEEDED_BLOCKED",
                "MEDIUM",
                {"total_amount": total, "explicit_budget": float(max_budget)},
            )
            raise CommerceError(
                "BUDGET_EXCEEDED",
                f"Order total ₹{total:.2f} exceeds your stated budget of ₹{float(max_budget):.2f}. "
                "Please remove or swap items before confirming.",
                400,
                {
                    "total_amount": total,
                    "subtotal": cart["subtotal"],
                    "delivery_fee": cart["delivery_fee"],
                    "tax": cart["tax"],
                    "explicit_budget": float(max_budget),
                },
            )

        requires_extra = total > HIGH_VALUE_THRESHOLD
        now = int(time.time())
        expires_at = now + CONFIRMATION_TTL_SECONDS
        confirmation_id = f"CFM-{secrets.token_urlsafe(12)}"
        cart_hash = compute_cart_hash(cart["items"], user_id, cart["restaurant_id"])

        # Invalidate any older pending confirmations so only the latest preview is valid
        _invalidate_confirmations(conn, user_id, "SUPERSEDED")

        conn.execute(
            """
            INSERT INTO order_confirmations (
                id, user_id, restaurant_id, cart_version, cart_hash, items_json,
                subtotal, delivery_fee, tax, total_amount, eta_minutes,
                delivery_address, explicit_budget, requires_extra_confirmation,
                created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                confirmation_id,
                user_id,
                cart["restaurant_id"],
                cart["cart_version"],
                cart_hash,
                json.dumps(cart["items"]),
                cart["subtotal"],
                cart["delivery_fee"],
                cart["tax"],
                total,
                cart["eta_minutes"],
                cart["delivery_address"],
                float(max_budget) if max_budget is not None else None,
                1 if requires_extra else 0,
                now,
                expires_at,
            ),
        )

        msg = (
            f"Ready to confirm ₹{total:.2f} from {cart['restaurant_name']} (ETA {cart['eta_minutes']} min)."
        )
        if requires_extra:
            msg += (
                f" Because this order exceeds ₹{HIGH_VALUE_THRESHOLD:.0f}, explicit extra "
                "high-value confirmation is required before placing it."
            )

        return {
            "ok": True,
            "confirmation_id": confirmation_id,
            "cart_version": cart["cart_version"],
            "restaurant_id": cart["restaurant_id"],
            "restaurant_name": cart["restaurant_name"],
            "items": cart["items"],
            "subtotal": cart["subtotal"],
            "delivery_fee": cart["delivery_fee"],
            "tax": cart["tax"],
            "total_amount": total,
            "eta_minutes": cart["eta_minutes"],
            "delivery_address": cart["delivery_address"],
            "explicit_budget": float(max_budget) if max_budget is not None else None,
            "within_budget": within_budget,
            "requires_extra_confirmation": requires_extra,
            "extra_confirmation_reason": (
                f"Order total ₹{total:.2f} is above ₹{HIGH_VALUE_THRESHOLD:.0f}."
                if requires_extra
                else None
            ),
            "expires_at": expires_at,
            "message": msg,
        }


def place_order(
    user_id: str,
    confirmation_id: str,
    confirm_high_value: bool = False,
    max_budget: float | None = None,
    delivery_instructions: str = "",
) -> dict[str, Any]:
    """Place an order only after verifying confirmation ownership, freshness, cart integrity, and all guardrails."""
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(
            "MISSING_CONFIRMATION",
            "A valid confirmation_id from preview_order is required before placing an order.",
            400,
        )
    cid = confirmation_id.strip()
    now = int(time.time())

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)

        conf = conn.execute(
            "SELECT * FROM order_confirmations WHERE id = ?", (cid,)
        ).fetchone()
        if not conf:
            log_security_event(
                conn, user_id, "INVALID_CONFIRMATION_ID", "HIGH", {"confirmation_id": cid}
            )
            raise CommerceError("INVALID_CONFIRMATION", "Invalid confirmation ID.", 400)

        if conf["user_id"] != user_id:
            log_security_event(
                conn,
                user_id,
                "CROSS_USER_CONFIRMATION_BLOCKED",
                "CRITICAL",
                {"confirmation_id": cid, "owner_id": conf["user_id"]},
            )
            raise CommerceError(
                "CROSS_USER_CONFIRMATION",
                "Confirmation ID does not belong to the authenticated user.",
                403,
            )

        if conf["used_at"] is not None:
            log_security_event(
                conn, user_id, "REUSED_CONFIRMATION_BLOCKED", "HIGH", {"confirmation_id": cid}
            )
            raise CommerceError(
                "CONFIRMATION_REUSED",
                "This confirmation ID has already been used. Call preview_order again for a new order.",
                409,
            )

        if conf["invalidated_reason"] is not None:
            raise CommerceError(
                "CONFIRMATION_INVALIDATED",
                f"This confirmation is no longer valid ({conf['invalidated_reason']}). Please preview your order again.",
                409,
                {"reason": conf["invalidated_reason"]},
            )

        if now >= int(conf["expires_at"]):
            raise CommerceError(
                "CONFIRMATION_EXPIRED",
                "This confirmation ID has expired. Please call preview_order again.",
                409,
            )

        # Recompute live cart and verify zero drift
        cart = _build_cart_payload(conn, user)
        if not cart["items"]:
            raise CommerceError("EMPTY_CART", "Your cart is empty.", 400)

        live_hash = compute_cart_hash(cart["items"], user_id, cart["restaurant_id"])
        if int(cart["cart_version"]) != int(conf["cart_version"]) or live_hash != conf["cart_hash"]:
            _invalidate_confirmations(conn, user_id, "CART_MODIFIED")
            raise CommerceError(
                "CART_MODIFIED",
                "Cart contents changed after preview. Please call preview_order again.",
                409,
            )

        # Re-validate every single dish and restaurant status at placement time
        for item in cart["items"]:
            dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (item["dish_id"],)).fetchone()
            if not dish:
                raise CommerceError("DISH_NOT_FOUND", f"Dish {item['dish_id']} not found.", 404)
            _validate_dish_for_user(conn, user, dish, check_open=True)

        if is_suspicious_address(cart["delivery_address"]):
            raise CommerceError("INVALID_ADDRESS", "Delivery address failed security validation.", 400)

        total = float(cart["total_amount"])
        max_budget = _checkout_limit(user, max_budget)
        # Re-check strictest explicit budget
        budgets = [
            float(b)
            for b in (conf["explicit_budget"], max_budget)
            if b is not None
        ]
        if budgets:
            strictest_budget = min(budgets)
            if total > strictest_budget:
                log_security_event(
                    conn,
                    user_id,
                    "BUDGET_EXCEEDED_AT_PLACE",
                    "HIGH",
                    {"total_amount": total, "budget": strictest_budget},
                )
                raise CommerceError(
                    "BUDGET_EXCEEDED",
                    f"Order total ₹{total:.2f} exceeds your budget of ₹{strictest_budget:.2f}.",
                    400,
                )

        if (total > HIGH_VALUE_THRESHOLD or bool(conf["requires_extra_confirmation"])) and not confirm_high_value:
            log_security_event(
                conn,
                user_id,
                "HIGH_VALUE_ORDER_UNCONFIRMED",
                "HIGH",
                {"total_amount": total, "threshold": HIGH_VALUE_THRESHOLD},
            )
            raise CommerceError(
                "EXTRA_CONFIRMATION_REQUIRED",
                f"Orders above ₹{HIGH_VALUE_THRESHOLD:.0f} require explicit high-value confirmation "
                "(confirm_high_value=true).",
                400,
                {"total_amount": total, "threshold": HIGH_VALUE_THRESHOLD},
            )

        # Atomic single-use claim on confirmation
        cursor = conn.execute(
            """
            UPDATE order_confirmations
            SET used_at = ?
            WHERE id = ? AND user_id = ? AND used_at IS NULL AND invalidated_reason IS NULL
            """,
            (now, cid, user_id),
        )
        if cursor.rowcount != 1:
            raise CommerceError(
                "CONFIRMATION_REUSED",
                "This confirmation ID was already consumed.",
                409,
            )

        order_id = f"ORD-{secrets.token_hex(4).upper()}"
        conn.execute(
            """
            INSERT INTO orders (
                id, user_id, restaurant_id, restaurant_name, confirmation_id, status,
                subtotal, delivery_fee, tax, total_amount, eta_minutes,
                delivery_address, delivery_instructions, placed_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'PLACED', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                user_id,
                cart["restaurant_id"],
                cart["restaurant_name"],
                cid,
                cart["subtotal"],
                cart["delivery_fee"],
                cart["tax"],
                total,
                cart["eta_minutes"],
                cart["delivery_address"],
                delivery_instructions.strip(),
                now,
                now,
            ),
        )
        for item in cart["items"]:
            conn.execute(
                """
                INSERT INTO order_items (
                    order_id, dish_id, dish_name, veg_type, jain_friendly,
                    spice_level, allergens_json, unit_price, quantity, prep_minutes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    item["dish_id"],
                    item["name"],
                    item["veg_type"],
                    1 if item["jain_friendly"] else 0,
                    item["spice_level"],
                    json.dumps(item["allergens"]),
                    item["unit_price"],
                    item["quantity"],
                    item["prep_minutes"],
                ),
            )

        # Avoid linking a later personal order to an edited group import.
        conn.execute("""UPDATE group_receipts SET order_id=? WHERE host=? AND order_id IS NULL
                     AND cart_version=(SELECT version FROM carts WHERE user_id=?)""",
                     (order_id,user_id,user_id))
        # Clear cart cleanly
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
        _bump_cart_version(conn, user_id, None)

        return _format_order_row(
            conn,
            conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone(),
        )


# --- Order Lifecycle, Tracking, Cancellation ---


def _advance_order_status_if_due(conn: sqlite3.Connection, row: sqlite3.Row) -> sqlite3.Row:
    if row["status"] in ("DELIVERED", "CANCELLED"):
        return row
    elapsed = max(0, int(time.time()) - int(row["placed_at"]))
    stage_idx = min(len(ORDER_STATUSES) - 1, elapsed // max(1, ORDER_STEP_SECONDS))
    target_status = ORDER_STATUSES[stage_idx]
    if ORDER_STATUSES.index(target_status) > ORDER_STATUSES.index(row["status"]):
        conn.execute(
            "UPDATE orders SET status = ?, updated_at = ? WHERE id = ?",
            (target_status, int(time.time()), row["id"]),
        )
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
    return row


def _format_order_row(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    row = _advance_order_status_if_due(conn, row)
    items_rows = conn.execute(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC", (row["id"],)
    ).fetchall()
    items = [
        {
            "dish_id": r["dish_id"],
            "dish_name": r["dish_name"],
            "veg_type": r["veg_type"],
            "jain_friendly": bool(r["jain_friendly"]),
            "spice_level": int(r["spice_level"]),
            "allergens": json.loads(r["allergens_json"] or "[]"),
            "unit_price": float(r["unit_price"]),
            "quantity": int(r["quantity"]),
            "line_total": round(float(r["unit_price"]) * int(r["quantity"]), 2),
            "prep_minutes": int(r["prep_minutes"]),
        }
        for r in items_rows
    ]

    status = row["status"]
    placed_at = int(row["placed_at"])
    eta = int(row["eta_minutes"])
    elapsed_min = max(0, (int(time.time()) - placed_at) // 60)
    remaining = 0 if status in ("DELIVERED", "CANCELLED") else max(1, eta - elapsed_min)

    history: list[dict[str, Any]] = []
    if status == "CANCELLED":
        history.append({"status": "PLACED", "timestamp": placed_at, "completed": True})
        history.append(
            {
                "status": "CANCELLED",
                "timestamp": int(row["cancelled_at"] or row["updated_at"]),
                "completed": True,
            }
        )
    else:
        cur_idx = ORDER_STATUSES.index(status)
        for i, st in enumerate(ORDER_STATUSES):
            history.append(
                {
                    "status": st,
                    "timestamp": placed_at + i * ORDER_STEP_SECONDS if i <= cur_idx else None,
                    "completed": i <= cur_idx,
                    "current": i == cur_idx,
                }
            )

    return {
        "ok": True,
        "id": row["id"],
        "user_id": row["user_id"],
        "restaurant_id": row["restaurant_id"],
        "restaurant_name": row["restaurant_name"],
        "status": status,
        "status_history": history,
        "subtotal": float(row["subtotal"]),
        "delivery_fee": float(row["delivery_fee"]),
        "tax": float(row["tax"]),
        "total_amount": float(row["total_amount"]),
        "eta_minutes": eta,
        "remaining_minutes": remaining,
        "delivery_address": row["delivery_address"],
        "delivery_instructions": row["delivery_instructions"],
        "placed_at": placed_at,
        "updated_at": int(row["updated_at"]),
        "cancelled_at": int(row["cancelled_at"]) if row["cancelled_at"] else None,
        "cancel_reason": row["cancel_reason"],
        "can_cancel": status in ("PLACED", "ACCEPTED"),
        "items": items,
    }


def list_orders(user_id: str, limit: int = 20) -> list[dict[str, Any]]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY placed_at DESC LIMIT ?",
            (user_id, max(1, min(limit, 100))),
        ).fetchall()
        return [_format_order_row(conn, r) for r in rows]


def track_order(user_id: str, order_id: str | None = None) -> dict[str, Any]:
    """Track a specific order or the user's most recent order."""
    with db_session() as conn:
        if order_id and order_id.strip():
            row = conn.execute(
                "SELECT * FROM orders WHERE UPPER(id) = UPPER(?)", (order_id.strip(),)
            ).fetchone()
            if not row:
                raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", 404)
            if row["user_id"] != user_id:
                log_security_event(
                    conn,
                    user_id,
                    "CROSS_USER_ORDER_ACCESS",
                    "CRITICAL",
                    {"order_id": row["id"], "owner_id": row["user_id"]},
                )
                raise CommerceError("FORBIDDEN", "Order not found.", 404)
        else:
            row = conn.execute(
                "SELECT * FROM orders WHERE user_id = ? ORDER BY placed_at DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            if not row:
                raise CommerceError(
                    "ORDER_NOT_FOUND", "You have not placed any orders yet.", 404
                )
        return _format_order_row(conn, row)


def cancel_order(user_id: str, order_id: str, reason: str = "Cancelled by user") -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(id) = UPPER(?)", (order_id.strip(),)
        ).fetchone()
        if not row:
            raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found.", 404)
        if row["user_id"] != user_id:
            log_security_event(
                conn,
                user_id,
                "CROSS_USER_CANCEL_BLOCKED",
                "CRITICAL",
                {"order_id": row["id"], "owner_id": row["user_id"]},
            )
            raise CommerceError("FORBIDDEN", "Order not found.", 404)

        row = _advance_order_status_if_due(conn, row)
        if row["status"] == "CANCELLED":
            raise CommerceError("ALREADY_CANCELLED", "This order is already cancelled.", 409)
        if row["status"] not in ("PLACED", "ACCEPTED"):
            raise CommerceError(
                "CANNOT_CANCEL",
                f"Cannot cancel order in '{row['status']}' stage. Orders can only be cancelled while PLACED or ACCEPTED.",
                409,
                {"status": row["status"]},
            )
        now = int(time.time())
        conn.execute(
            """
            UPDATE orders
            SET status = 'CANCELLED', cancelled_at = ?, cancel_reason = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (now, reason.strip()[:250], now, row["id"], user_id),
        )
        updated = conn.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
        return _format_order_row(conn, updated)


# --- Bonus: Personalized & Time-Based Recommendations ---


def get_recommendations(user_id: str, hour_ist: int | None = None, limit: int = 8) -> dict[str, Any]:
    """Return personalized dishes based on order history + time-of-day meal slot."""
    if hour_ist is None:
        now_ist = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30)))
        hour_ist = now_ist.hour

    if 5 <= hour_ist < 11:
        slot, keywords = "Breakfast", ["dosa", "idli", "poha", "paratha", "vada", "upma", "uttapam", "chai", "coffee"]
    elif 11 <= hour_ist < 16:
        slot, keywords = "Lunch", ["thali", "biryani", "rice", "dal", "roti", "bowl", "curry", "pulao", "paneer"]
    elif 16 <= hour_ist < 19:
        slot, keywords = "Evening Snacks", ["chaat", "samosa", "momos", "pakora", "tikka", "roll", "manchurian", "fries", "dessert"]
    elif 19 <= hour_ist < 23:
        slot, keywords = "Dinner", ["biryani", "curry", "paneer", "naan", "masala", "noodles", "tikka", "dal", "fish", "chicken"]
    else:
        slot, keywords = "Late-Night Cravings", ["biryani", "noodles", "roll", "manchurian", "dessert", "gulab", "ice cream", "dosa"]

    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        past_rows = conn.execute(
            """
            SELECT oi.dish_name, r.cuisine, COUNT(*) AS cnt
            FROM order_items oi
            JOIN orders o ON o.id = oi.order_id
            JOIN restaurants r ON r.id = o.restaurant_id
            WHERE o.user_id = ?
            GROUP BY oi.dish_name, r.cuisine
            ORDER BY cnt DESC
            LIMIT 10
            """,
            (user_id,),
        ).fetchall()

        fav_cuisines = [r["cuisine"].lower() for r in past_rows]
        fav_terms = [r["dish_name"].lower().split()[0] for r in past_rows if r["dish_name"]]

        user_allergens = set(json.loads(user["allergens_json"] or "[]"))
        rows = conn.execute(
            """
            SELECT d.*, r.name AS rest_name, r.city AS rest_city, r.cuisine AS rest_cuisine,
                   r.is_open AS rest_is_open, r.lat AS rest_lat, r.lng AS rest_lng
            FROM dishes d
            JOIN restaurants r ON r.id = d.restaurant_id
            WHERE r.city = ? AND r.is_open = 1
            """,
            (user["city"],),
        ).fetchall()

        scored: list[tuple[float, dict[str, Any]]] = []
        for r in rows:
            dish_out = _row_to_dish_out(r, float(user["lat"]), float(user["lng"]))
            if not diet_allows_dish(user["diet"], dish_out["veg_type"], dish_out["jain_friendly"]):
                continue
            if user_allergens & set(dish_out["allergens"]):
                continue
            name_low = dish_out["name"].lower()
            cui_low = dish_out["restaurant_cuisine"].lower()
            score = dish_out["rating"] * 2.0
            reason_parts = []
            if any(k in name_low for k in keywords):
                score += 3.0
                reason_parts.append(f"Ideal for {slot}")
            if cui_low in fav_cuisines:
                score += 2.5
                reason_parts.append("Matches your past cuisine")
            if any(t in name_low for t in fav_terms):
                score += 2.0
                reason_parts.append("Inspired by past orders")
            if dish_out["price"] <= float(user["default_budget"]):
                score += 1.0
            dish_out["recommendation_reason"] = (
                " · ".join(reason_parts) if reason_parts else f"Top-rated in {user['city']}"
            )
            scored.append((score, dish_out))

    scored.sort(key=lambda x: (-x[0], x[1]["eta_minutes"]))
    return {
        "ok": True,
        "meal_slot": slot,
        "city": user["city"],
        "based_on_past_orders": len(past_rows) > 0,
        "recommendations": [x[1] for x in scored[:limit]],
    }


# --- Bonus: Group Ordering via Shareable Links ---


def create_group_order(user_id: str, restaurant_id: str, title: str = "Team Feast") -> dict[str, Any]:
    with db_session() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        rest = conn.execute(
            "SELECT * FROM restaurants WHERE UPPER(id) = UPPER(?)", (restaurant_id.strip(),)
        ).fetchone()
        if not rest:
            raise CommerceError("RESTAURANT_NOT_FOUND", "Restaurant not found.", 404)
        if not rest["is_open"]:
            raise CommerceError("RESTAURANT_CLOSED", f"{rest['name']} is currently closed.", 409)
        code = secrets.token_urlsafe(6).upper().replace("-", "A").replace("_", "B")[:8]
        now = int(time.time())
        conn.execute(
            """
            INSERT INTO group_orders (code, host_user_id, restaurant_id, restaurant_name, title, city, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """,
            (code, user_id, rest["id"], rest["name"], title.strip(), rest["city"], now),
        )
    return get_group_order(code)


def get_group_order(code: str) -> dict[str, Any]:
    with db_session() as conn:
        g = conn.execute(
            "SELECT * FROM group_orders WHERE UPPER(code) = UPPER(?)", (code.strip(),)
        ).fetchone()
        if not g:
            raise CommerceError("GROUP_NOT_FOUND", "Group order link not found.", 404)
        items_rows = conn.execute(
            "SELECT * FROM group_order_items WHERE group_code = ? ORDER BY id ASC", (g["code"],)
        ).fetchall()
        items = [
            {
                "id": r["id"],
                "participant_name": r["participant_name"],
                "dish_id": r["dish_id"],
                "dish_name": r["dish_name"],
                "item_id": r["id"],
                "user_id": r["user_id"],
                "unit_price": float(r["unit_price"]),
                "quantity": int(r["quantity"]),
                "line_total": round(float(r["unit_price"]) * int(r["quantity"]), 2),
            }
            for r in items_rows
        ]
        subtotal = round(sum(i["line_total"] for i in items), 2)
        fee, tax, total = calculate_pricing(subtotal)
        members = [{"user_id": m["user_id"], "name": m["name"]} for m in conn.execute("SELECT * FROM group_members WHERE group_code=? AND removed=0 AND user_id != ? ORDER BY joined_at", (g["code"], g["host_user_id"]))]
        host = conn.execute("SELECT name FROM users WHERE id=?", (g["host_user_id"],)).fetchone()
        members.insert(0, {"user_id": g["host_user_id"], "name": host["name"].split()[0] if host else "Host"})
        return {
            "ok": True,
            "members": members,
            "created_at": dict(g).get("created_at"),
            "code": g["code"],
            "title": g["title"],
            "restaurant_id": g["restaurant_id"],
            "restaurant_name": g["restaurant_name"],
            "city": g["city"],
            "status": "CLOSED" if g["status"] == "OPEN" and _is_closed(conn, g["code"]) else g["status"],
            "host_user_id": g["host_user_id"],
            "items": items,
            "subtotal": subtotal,
            "delivery_fee": fee,
            "tax": tax,
            "total_amount": total,
        }


def set_group_item(user_id: str, code: str, item_id: int, quantity: int) -> dict[str, Any]:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT i.user_id, g.host_user_id, g.status, g.code FROM group_order_items i JOIN group_orders g ON g.code = i.group_code WHERE i.id = ? AND UPPER(g.code) = UPPER(?)",
            (item_id, code.strip()),
        ).fetchone()
        if not row:
            raise CommerceError("ITEM_NOT_FOUND", "Group item not found.", 404)
        if user_id not in (row["user_id"], row["host_user_id"]):
            raise CommerceError("FORBIDDEN", "You can only change your own items.", 403)
        if row["status"] != "OPEN" or _is_closed(conn, row["code"]):
            raise CommerceError("GROUP_CLOSED", "This group order is closed.", 409)
        if quantity == 0:
            conn.execute("DELETE FROM group_order_items WHERE id = ?", (item_id,))
        else:
            conn.execute("UPDATE group_order_items SET quantity = ? WHERE id = ?", (min(quantity, MAX_ITEM_QUANTITY), item_id))
    return get_group_order(code)


def _is_closed(conn, code: str) -> bool:
    return conn.execute("SELECT 1 FROM group_closed WHERE group_code=?", (code,)).fetchone() is not None


def _join(conn, code: str, user_id: str) -> None:
    old = conn.execute("SELECT removed FROM group_members WHERE group_code=? AND user_id=?", (code, user_id)).fetchone()
    if old and old["removed"] == 1:
        raise CommerceError("FORBIDDEN", "The host removed you from this group.", 403)
    user = conn.execute("SELECT name FROM users WHERE id=?", (user_id,)).fetchone()
    conn.execute("INSERT INTO group_members (group_code,user_id,name,removed,joined_at) VALUES (?,?,?,0,?) ON CONFLICT(group_code,user_id) DO UPDATE SET removed=0", (code, user_id, user["name"].split()[0], int(time.time())))


def _open_group(conn, code: str):
    g = conn.execute("SELECT * FROM group_orders WHERE UPPER(code)=UPPER(?)", (code.strip(),)).fetchone()
    if not g:
        raise CommerceError("GROUP_NOT_FOUND", "Group order not found.", 404)
    if g["status"] == "LOCKED":
        raise CommerceError("GROUP_CLOSED", "This group was already added to the cart.", 409)
    return g


def join_group(user_id: str, code: str) -> dict[str, Any]:
    with db_session() as conn:
        g = _open_group(conn, code)
        if _is_closed(conn, g["code"]):
            raise CommerceError("GROUP_CLOSED", "This group is closed.", 409)
        _join(conn, g["code"], user_id)
    return get_group_order(code)


def remove_group_member(actor: str, code: str, target: str) -> dict[str, Any]:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        g = _open_group(conn, code)
        host = g["host_user_id"]
        if target == host or actor not in (target, host):
            raise CommerceError("FORBIDDEN", "You cannot remove this participant.", 403)
        if not conn.execute("SELECT 1 FROM group_members WHERE group_code=? AND user_id=? AND removed=0",(g["code"],target)).fetchone():
            raise CommerceError("FORBIDDEN","No active membership.",403)
        conn.execute("UPDATE group_members SET removed=? WHERE group_code=? AND user_id=?", (1 if actor == host else 2, g["code"], target))
        conn.execute("DELETE FROM group_order_items WHERE group_code=? AND user_id=?", (g["code"], target))
    return group_view(code,actor)


def set_group_open(actor: str, code: str, is_open: bool) -> dict[str, Any]:
    with db_session() as conn:
        g = _open_group(conn, code)
        if g["host_user_id"] != actor:
            raise CommerceError("FORBIDDEN", "Only the host can close or reopen the group.", 403)
        conn.execute("DELETE FROM group_closed WHERE group_code=?" if is_open else "INSERT OR IGNORE INTO group_closed VALUES (?)", (g["code"],))
    return group_view(code,actor)


def add_group_order_item(
    code: str,
    participant_name: str,
    dish_id: str,
    quantity: int = 1,
    user_id: str | None = None,
) -> dict[str, Any]:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        g = conn.execute(
            "SELECT * FROM group_orders WHERE UPPER(code) = UPPER(?)", (code.strip(),)
        ).fetchone()
        if not g:
            raise CommerceError("GROUP_NOT_FOUND", "Group order not found.", 404)
        if g["status"] != "OPEN" or _is_closed(conn, g["code"]):
            raise CommerceError("GROUP_CLOSED", "This group order is no longer accepting items.", 409)
        dish = conn.execute(
            "SELECT * FROM dishes WHERE UPPER(id) = UPPER(?)", (dish_id.strip(),)
        ).fetchone()
        if not dish or dish["restaurant_id"] != g["restaurant_id"]:
            raise CommerceError(
                "INVALID_DISH",
                f"Dish must belong to {g['restaurant_name']} ({g['restaurant_id']}).",
                400,
            )
        if user_id:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if user:
                _validate_dish_for_user(conn, user, dish, check_open=True)
        if user_id:
            _join(conn, g["code"], user_id)
        now = int(time.time())
        conn.execute(
            """
            INSERT INTO group_order_items (
                group_code, participant_name, user_id, dish_id, dish_name, unit_price, quantity, added_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g["code"],
                participant_name.strip()[:80],
                user_id,
                dish["id"],
                dish["name"],
                float(dish["price"]),
                int(quantity),
                now,
            ),
        )
    return get_group_order(code)


def import_group_to_host_cart(user_id: str, code: str) -> dict[str, Any]:
    """Import items from a group order into the host's cart with full guardrail validation."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        g = conn.execute(
            "SELECT * FROM group_orders WHERE UPPER(code) = UPPER(?)", (code.strip(),)
        ).fetchone()
        if not g:
            raise CommerceError("GROUP_NOT_FOUND", "Group order not found.", 404)
        if g["host_user_id"] != user_id:
            raise CommerceError("FORBIDDEN", "Only the group host can import this group order.", 403)
        if g["status"] == "LOCKED":
            raise CommerceError("GROUP_CLOSED","This group has already been added to the cart.",409)
        items = conn.execute(
            "SELECT dish_id, SUM(quantity) AS qty FROM group_order_items WHERE group_code = ? GROUP BY dish_id",
            (g["code"],),
        ).fetchall()
        if not items:
            raise CommerceError("EMPTY_GROUP", "No items in this group order yet.", 400)

        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise CommerceError("USER_NOT_FOUND", "User not found.", 401)
        restaurant = conn.execute("SELECT city FROM restaurants WHERE id=?", (g["restaurant_id"],)).fetchone()
        if not restaurant or restaurant["city"] != user["city"]:
            raise CommerceError("CITY_MISMATCH","Select the group's city before adding these dishes.",409)
        cart = _build_cart_payload(conn,user)
        if cart["items"] and cart["restaurant_id"] != g["restaurant_id"]:
            raise CommerceError("CART_CONFLICT","Finish your current restaurant order first. Your cart is unchanged.",409)
        existing = {item["dish_id"]: item["quantity"] for item in cart["items"]}
        if any(it["qty"] + existing.get(it["dish_id"],0) > MAX_ITEM_QUANTITY for it in items):
            raise CommerceError("INVALID_QUANTITY", "Group quantity exceeds the per-dish limit.", 400)
        # Validate every item before touching cart
        for it in items:
            dish = conn.execute("SELECT * FROM dishes WHERE id = ?", (it["dish_id"],)).fetchone()
            _validate_dish_for_user(conn, user, dish, check_open=True)


        now = int(time.time())
        for it in items:
            conn.execute(
                "INSERT INTO cart_items (user_id, dish_id, quantity, added_at) VALUES (?, ?, ?, ?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=quantity+excluded.quantity",
                (user_id, it["dish_id"], int(it["qty"]), now),
            )
        conn.execute("UPDATE group_orders SET status = 'LOCKED' WHERE code = ?", (g["code"],))
        version = _bump_cart_version(conn, user_id, g["restaurant_id"])
        conn.execute("INSERT INTO group_receipts(code,host,cart_version) VALUES(?,?,?)",
                     (g["code"],user_id,version))
        return _build_cart_payload(conn, user)


def get_security_audit_summary(user_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
    with db_session() as conn:
        if user_id:
            rows = conn.execute(
                """
                SELECT event_type, severity, detail_json, created_at
                FROM security_audit_log
                WHERE user_id = ?
                ORDER BY id DESC LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT event_type, severity, detail_json, created_at FROM security_audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "event_type": r["event_type"],
                "severity": r["severity"],
                "detail": json.loads(r["detail_json"]),
                "created_at": int(r["created_at"]),
            }
            for r in rows
        ]

def group_view(code, viewer):
    group = get_group_order(code)
    if not viewer or not any(m["user_id"] == viewer for m in group["members"]):
        return dict(ok=True, items=[], code=group["code"], status=group["status"],
                    restaurant_name=group["restaurant_name"], invitation=True)
    if group["status"] == "LOCKED":
        with db_session() as conn:
            row = conn.execute("""SELECT o.* FROM orders o JOIN group_receipts r
                ON r.order_id=o.id WHERE r.code=?""",(group["code"],)).fetchone()
            if row:
                row = _advance_order_status_if_due(conn,row)
                remaining = max(1, row["eta_minutes"]-max(0,int(time.time())-row["placed_at"])//60)
                group["tracking"] = dict(id=row["id"], status=row["status"],
                    minutes=0 if row["status"] in ("DELIVERED","CANCELLED") else remaining)
    return group
