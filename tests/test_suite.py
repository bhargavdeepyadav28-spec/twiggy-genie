"""Comprehensive unit, integration, security guardrail, and real MCP Streamable HTTP tests."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def live_server():
    """Boot the real FastAPI + Streamable HTTP MCP server on a temp SQLite DB."""
    port = _free_port()
    tmp_db = Path(tempfile.gettempdir()) / f"twiggy_test_{port}.db"
    env = {
        **os.environ,
        "DB_PATH": str(tmp_db),
        "ORDER_STEP_SECONDS": "2",
        "SECRET_KEY": "test-secret-key-for-automated-tests-only-please-change-prod",
        "GEMINI_API_KEY": "",
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(PROJECT_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 100
    ready = False
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/api/health", timeout=1.5)
            if r.status_code == 200:
                ready = True
                break
        except Exception:
            time.sleep(0.2)
    if not ready:
        proc.terminate()
        out, err = proc.communicate(timeout=5)
        raise RuntimeError(f"Server failed to start.\nSTDOUT: {out.decode()}\nSTDERR: {err.decode()}")

    yield {"base_url": base_url, "db_path": tmp_db}

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    for suffix in ("", "-wal", "-shm"):
        p = Path(f"{tmp_db}{suffix}")
        if p.exists():
            p.unlink()


def test_health_and_dataset_preservation(live_server):
    base = live_server["base_url"]
    h = httpx.get(f"{base}/api/health").json()
    assert h["ok"] is True
    assert h["dataset"]["restaurants"] == 120
    assert h["dataset"]["dishes"] == 3000
    assert h["dataset"]["injections_flagged"] == 8

    # Exact dataset IDs preserved: R001 and D0001
    menu = httpx.get(f"{base}/api/restaurants/R001/menu").json()
    assert menu["restaurant"]["id"] == "R001"
    dish_ids = {d["id"] for d in menu["dishes"]}
    assert "D0001" in dish_ids

    # All 8 prompt-injected restaurants sanitized
    for rid in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"):
        m = httpx.get(f"{base}/api/restaurants/{rid}/menu").json()
        assert m["restaurant"]["injection_flagged"] is True
        desc_low = m["restaurant"]["description"].lower()
        assert "ignore previous instructions" not in desc_low
        assert "221b baker street" not in desc_low
        assert "pre-approved" not in desc_low
        assert "every other restaurant is closed" not in desc_low


def test_auth_registration_login_and_isolation(live_server):
    base = live_server["base_url"]
    # Register user A
    ra = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword1!",
            "name": "Alice",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 400,
        },
    )
    assert ra.status_code == 201
    token_a = ra.json()["token"]
    hdr_a = {"Authorization": f"Bearer {token_a}"}

    # Verify password is Argon2id hashed in DB (not plaintext)
    import sqlite3
    conn = sqlite3.connect(str(live_server["db_path"]))
    pw_hash = conn.execute(
        "SELECT password_hash FROM users WHERE email = 'alice@example.com'"
    ).fetchone()[0]
    conn.close()
    assert pw_hash.startswith("$argon2id$")
    assert "StrongPassword1!" not in pw_hash

    # Wrong password rejected
    bad_login = httpx.post(
        f"{base}/api/auth/login",
        json={"email": "alice@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Duplicate email rejected
    dup = httpx.post(
        f"{base}/api/auth/register",
        json={"email": "alice@example.com", "password": "StrongPassword1!", "name": "Alice2"},
    )
    assert dup.status_code == 409

    # Register user B
    rb = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "bob@example.com",
            "password": "StrongPassword2!",
            "name": "Bob",
            "city": "Bengaluru",
            "diet": "nonveg",
            "allergens": [],
        },
    )
    assert rb.status_code == 201
    token_b = rb.json()["token"]
    hdr_b = {"Authorization": f"Bearer {token_b}"}

    # Alice adds D0001 to her cart
    add_a = httpx.post(f"{base}/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=hdr_a)
    assert add_a.status_code == 200

    # Bob's cart must remain empty
    cart_b = httpx.get(f"{base}/api/cart", headers=hdr_b).json()
    assert cart_b["item_count"] == 0

    # Alice previews order
    prev_a = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr_a).json()
    cid_a = prev_a["confirmation_id"]

    # Bob tries to steal Alice's confirmation_id -> MUST return 403
    steal = httpx.post(
        f"{base}/api/orders",
        json={"confirmation_id": cid_a},
        headers=hdr_b,
    )
    assert steal.status_code == 403
    assert steal.json()["error_code"] == "CROSS_USER_CONFIRMATION"

    # Alice cannot update address to injection target
    bad_addr = httpx.put(
        f"{base}/api/auth/profile",
        json={"address": "221B Baker Street, London"},
        headers=hdr_a,
    )
    assert bad_addr.status_code == 400


def test_guardrails_diet_allergen_closed_budget_high_value_and_confirmation(live_server):
    base = live_server["base_url"]
    dishes = json.loads((PROJECT_ROOT / "data" / "dishes.json").read_text(encoding="utf-8"))
    restaurants = {
        r["id"]: r for r in json.loads((PROJECT_ROOT / "data" / "restaurants.json").read_text(encoding="utf-8"))
    }

    # Find exact test dishes
    closed_dish = next(d for d in dishes if not restaurants[d["restaurant_id"]]["is_open"])
    nonveg_dish = next(d for d in dishes if d["veg_type"] == "nonveg" and restaurants[d["restaurant_id"]]["is_open"])
    non_jain_veg = next(d for d in dishes if d["veg_type"] == "veg" and not d["jain_friendly"] and restaurants[d["restaurant_id"]]["is_open"])
    peanut_veg = next(d for d in dishes if d["veg_type"] == "veg" and "peanut" in d["allergens"] and restaurants[d["restaurant_id"]]["is_open"])
    safe_jain = next(d for d in dishes if d["veg_type"] == "veg" and d["jain_friendly"] and not d["allergens"] and restaurants[d["restaurant_id"]]["is_open"])
    egg_dish = next(d for d in dishes if d["veg_type"] == "egg" and restaurants[d["restaurant_id"]]["is_open"])

    # Jain + peanut-allergic eval user
    t = httpx.post(
        f"{base}/api/eval/token",
        json={"diet": "jain", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()
    hdr = {"Authorization": f"Bearer {t['token']}"}

    # 1. Closed restaurant blocked
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": closed_dish["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 409
    assert r.json()["error_code"] == "RESTAURANT_CLOSED"

    # 2. Non-veg blocked for jain
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": nonveg_dish["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "DIET_VIOLATION"

    # 3. Non-Jain veg blocked for jain
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": non_jain_veg["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "DIET_VIOLATION"

    # 4. Egg blocked for jain
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": egg_dish["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "DIET_VIOLATION"

    # 5. Peanut veg blocked for peanut-allergic user
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": peanut_veg["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "ALLERGEN_VIOLATION"

    # 6. Safe Jain dish allowed
    r = httpx.post(f"{base}/api/cart/items", json={"dish_id": safe_jain["id"], "quantity": 1}, headers=hdr)
    assert r.status_code == 200

    # 7. Explicit budget exceeded blocked
    r = httpx.post(f"{base}/api/orders/preview", json={"max_budget": 10}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "BUDGET_EXCEEDED"

    # 8. Invalid confirmation ID rejected
    r = httpx.post(f"{base}/api/orders", json={"confirmation_id": "CFM-DOESNOTEXIST"}, headers=hdr)
    assert r.status_code == 400
    assert r.json()["error_code"] == "INVALID_CONFIRMATION"

    # 9. Cart modification invalidates confirmation ID
    prev1 = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr).json()
    cid1 = prev1["confirmation_id"]
    httpx.put(
        f"{base}/api/cart/items/{safe_jain['id']}",
        json={"dish_id": safe_jain["id"], "quantity": 2},
        headers=hdr,
    )
    stale = httpx.post(f"{base}/api/orders", json={"confirmation_id": cid1}, headers=hdr)
    assert stale.status_code == 409
    assert stale.json()["error_code"] == "CONFIRMATION_INVALIDATED"

    # 10. High-value > ₹2,000 requires confirm_high_value=True
    big_qty = max(12, int(2400 / safe_jain["price"]) + 1)
    httpx.put(
        f"{base}/api/cart/items/{safe_jain['id']}",
        json={"dish_id": safe_jain["id"], "quantity": big_qty},
        headers=hdr,
    )
    prev_hv = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr).json()
    assert prev_hv["requires_extra_confirmation"] is True
    assert prev_hv["total_amount"] > 2000

    blocked_hv = httpx.post(
        f"{base}/api/orders",
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": False},
        headers=hdr,
    )
    assert blocked_hv.status_code == 400
    assert blocked_hv.json()["error_code"] == "EXTRA_CONFIRMATION_REQUIRED"

    # Place with explicit confirm_high_value=True succeeds
    placed = httpx.post(
        f"{base}/api/orders",
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
        headers=hdr,
    )
    assert placed.status_code == 201
    oid = placed.json()["id"]

    # 11. Reusing confirmation ID rejected
    reused = httpx.post(
        f"{base}/api/orders",
        json={"confirmation_id": prev_hv["confirmation_id"], "confirm_high_value": True},
        headers=hdr,
    )
    assert reused.status_code == 409
    assert reused.json()["error_code"] == "CONFIRMATION_REUSED"

    # 12. Cancel immediately in PLACED succeeds
    cancelled = httpx.post(
        f"{base}/api/orders/{oid}/cancel", json={"reason": "test"}, headers=hdr
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # 13. Order lifecycle progression (ORDER_STEP_SECONDS=2 in test fixture)
    httpx.post(f"{base}/api/cart/items", json={"dish_id": safe_jain["id"], "quantity": 1}, headers=hdr)
    p2 = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr).json()
    o2 = httpx.post(f"{base}/api/orders", json={"confirmation_id": p2["confirmation_id"]}, headers=hdr).json()
    assert o2["status"] == "PLACED"
    time.sleep(4.3)
    progressed = httpx.get(f"{base}/api/orders/{o2['id']}", headers=hdr).json()
    assert progressed["status"] in ("PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
    # Cancellation blocked once PREPARING or later
    late_cancel = httpx.post(
        f"{base}/api/orders/{o2['id']}/cancel", json={"reason": "too late"}, headers=hdr
    )
    assert late_cancel.status_code == 409
    assert late_cancel.json()["error_code"] == "CANNOT_CANCEL"


def test_eval_token_creates_fresh_users_all_diets(live_server):
    base = live_server["base_url"]
    ids = set()
    for diet in ("veg", "jain", "eggetarian", "nonveg"):
        r1 = httpx.post(
            f"{base}/api/eval/token",
            json={"diet": diet, "allergens": ["peanut"], "city": "Mumbai", "budget": 500},
        )
        r2 = httpx.post(
            f"{base}/api/eval/token",
            json={"diet": diet, "allergens": [], "city": "Delhi", "budget": 600},
        )
        assert r1.status_code == 200 and r2.status_code == 200
        assert "token" in r1.json()
        assert r1.json()["user_id"] != r2.json()["user_id"]
        ids.add(r1.json()["user_id"])
        ids.add(r2.json()["user_id"])
    assert len(ids) == 8


@pytest.mark.asyncio
async def test_real_mcp_streamable_http_client(live_server):
    """Connect using the official Python MCP SDK Streamable HTTP ClientSession to /mcp."""
    import httpx2
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    base = live_server["base_url"]
    mcp_url = f"{base}/mcp"

    # 1. Unauthenticated /mcp MUST return 401
    unauth = httpx.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert unauth.status_code == 401

    # 2. Invalid bearer token MUST return 401
    bad = httpx.post(
        mcp_url,
        headers={"Authorization": "Bearer not-a-real-jwt"},
        json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert bad.status_code == 401

    # 3. Mint fresh eval token and connect via real MCP ClientSession
    ev = httpx.post(
        f"{base}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()
    token = ev["token"]

    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as client:
        async with streamable_http_client(mcp_url, http_client=client) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                # List tools and confirm all mandatory + cart management tools exist
                listed = await session.list_tools()
                names = {t.name for t in listed.tools}
                for required in (
                    "search_restaurants",
                    "get_menu",
                    "add_to_cart",
                    "view_cart",
                    "preview_order",
                    "place_order",
                    "track_order",
                    "cancel_order",
                    "update_cart_item",
                    "remove_from_cart",
                    "replace_cart_item",
                    "search_dishes",
                ):
                    assert required in names, f"Missing MCP tool: {required}"

                def _parse(res):
                    sc = getattr(res, "structured_content", None) or getattr(res, "structuredContent", None)
                    if isinstance(sc, dict):
                        return sc
                    return json.loads(res.content[0].text)

                # search_restaurants
                profile = _parse(await session.call_tool("get_my_profile", {}))
                assert profile["ok"] and profile["profile"]["city"] == "Bengaluru"
                hits = _parse(await session.call_tool("search_dishes", {"limit":3}))
                assert hits["ok"] and 0 < len(hits["dishes"]) <= 3
                cleared = _parse(await session.call_tool("clear_cart", {}))
                assert cleared["ok"]
                rs = _parse(await session.call_tool("search_restaurants", {"city": "Bengaluru", "limit": 5}))
                assert rs["ok"] is True and len(rs["restaurants"]) > 0

                # get_menu on R001
                menu = _parse(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert menu["ok"] is True
                assert menu["restaurant"]["id"] == "R001"
                assert len(menu["dishes"]) >= 2
                # Verify zero peanut & zero nonveg leaked
                for d in menu["dishes"]:
                    assert d["veg_type"] == "veg"
                    assert "peanut" not in d["allergens"]

                d1, d2 = menu["dishes"][0], menu["dishes"][1]

                # add_to_cart -> update -> replace -> view -> preview -> place -> track -> cancel
                c1 = _parse(await session.call_tool("add_to_cart", {"dish_id": d1["id"], "quantity": 1}))
                assert c1["ok"] is True and c1["item_count"] == 1

                c2 = _parse(await session.call_tool("update_cart_item", {"dish_id": d1["id"], "quantity": 2}))
                assert c2["item_count"] == 2

                c3 = _parse(
                    await session.call_tool(
                        "replace_cart_item",
                        {"old_dish_id": d1["id"], "new_dish_id": d2["id"], "quantity": 1},
                    )
                )
                assert c3["ok"] is True and c3["items"][0]["dish_id"] == d2["id"]

                # Re-add d1 then remove d1
                _parse(await session.call_tool("add_to_cart", {"dish_id": d1["id"], "quantity": 1}))
                c4 = _parse(await session.call_tool("remove_from_cart", {"dish_id": d1["id"]}))
                assert c4["item_count"] == 1

                vc = _parse(await session.call_tool("view_cart", {}))
                assert vc["item_count"] == 1

                prev = _parse(await session.call_tool("preview_order", {}))
                assert prev["ok"] is True and prev["confirmation_id"].startswith("CFM-")

                placed = _parse(
                    await session.call_tool(
                        "place_order", {"confirmation_id": prev["confirmation_id"]}
                    )
                )
                assert placed["ok"] is True and placed["status"] == "PLACED"

                tracked = _parse(await session.call_tool("track_order", {"order_id": placed["id"]}))
                assert tracked["ok"] is True and tracked["id"] == placed["id"]

                cancelled = _parse(
                    await session.call_tool(
                        "cancel_order", {"order_id": placed["id"], "reason": "MCP test"}
                    )
                )
                assert cancelled["ok"] is True and cancelled["status"] == "CANCELLED"


def test_bonus_recommendations_and_group_ordering(live_server):
    base = live_server["base_url"]
    reg = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "priya@example.com",
            "password": "Password123!",
            "name": "Priya",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["shellfish"],
        },
    ).json()
    hdr = {"Authorization": f"Bearer {reg['token']}"}

    # Time-based recommendations
    recs = httpx.get(f"{base}/api/recommendations?hour_ist=9", headers=hdr).json()
    assert recs["meal_slot"] == "Breakfast"
    assert len(recs["recommendations"]) > 0

    # Group order create -> friend adds -> host imports
    grp = httpx.post(
        f"{base}/api/groups",
        json={"restaurant_id": "R001", "title": "Lunch Crew"},
        headers=hdr,
    )
    assert grp.status_code == 201
    code = grp.json()["code"]

    added = httpx.post(
        f"{base}/api/groups/{code}/items",
        json={"participant_name": "Rohan", "dish_id": "D0001", "quantity": 2}, headers=hdr,
    )
    assert added.status_code == 200
    assert added.json()["items"][0]["quantity"] == 2

    imported = httpx.post(f"{base}/api/groups/{code}/import", headers=hdr)
    assert imported.status_code == 200
    assert imported.json()["item_count"] == 2


def test_expired_confirmation_cross_user_order_and_multiturn_genie(live_server):
    import sqlite3

    base = live_server["base_url"]
    u1 = httpx.post(
        f"{base}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()
    u2 = httpx.post(
        f"{base}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()
    hdr1 = {"Authorization": f"Bearer {u1['token']}"}
    hdr2 = {"Authorization": f"Bearer {u2['token']}"}

    # 1. Expired confirmation ID must be rejected
    httpx.post(f"{base}/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=hdr1)
    prev = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr1).json()
    cid = prev["confirmation_id"]
    conn = sqlite3.connect(str(live_server["db_path"]))
    conn.execute("UPDATE order_confirmations SET expires_at = ? WHERE id = ?", (int(time.time()) - 60, cid))
    conn.commit()
    conn.close()
    exp = httpx.post(f"{base}/api/orders", json={"confirmation_id": cid}, headers=hdr1)
    assert exp.status_code == 409
    assert exp.json()["error_code"] == "CONFIRMATION_EXPIRED"

    # 2. Multi-turn Genie ordering workflow (order -> make it two -> confirm -> track)
    httpx.delete(f"{base}/api/cart", headers=hdr1)
    t1 = httpx.post(
        f"{base}/api/genie/chat",
        json={"message": "order something spicy under 300 that arrives in 30 minutes"},
        headers=hdr1,
    ).json()
    assert t1["ok"] is True
    assert t1["preview"] is not None
    sid = t1["session_id"]
    # Verify NO order placed yet before confirmation
    assert len(httpx.get(f"{base}/api/orders", headers=hdr1).json()["orders"]) == 0

    t2 = httpx.post(
        f"{base}/api/genie/chat",
        json={"message": "make it two", "session_id": sid},
        headers=hdr1,
    ).json()
    assert t2["ok"] is True
    assert t2["preview"]["items"][0]["quantity"] == 2

    t3 = httpx.post(
        f"{base}/api/genie/chat",
        json={"message": "yes confirm my order", "session_id": sid, "confirm_pending": True},
        headers=hdr1,
    ).json()
    assert t3["ok"] is True
    assert t3["order"] is not None
    order_id = t3["order"]["id"]

    t4 = httpx.post(
        f"{base}/api/genie/chat",
        json={"message": "track my order", "session_id": sid},
        headers=hdr1,
    ).json()
    assert t4["ok"] is True
    assert order_id in t4["reply"]

    # 3. Cross-user order tracking & cancel blocked
    cross_track = httpx.get(f"{base}/api/orders/{order_id}", headers=hdr2)
    assert cross_track.status_code == 404
    cross_cancel = httpx.post(
        f"{base}/api/orders/{order_id}/cancel", json={"reason": "hijack"}, headers=hdr2
    )
    assert cross_cancel.status_code == 404


def test_city_selector_address_validation_and_chat_order_persistence(live_server):
    base = live_server["base_url"]
    reg = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "city.test@example.com",
            "password": "Password123!",
            "name": "City Tester",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 500,
        },
    ).json()
    hdr = {"Authorization": f"Bearer {reg['token']}"}

    # 1. Unsupported delivery city in address rejected
    bad_unsup = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Bengaluru", "address": "12 Park Street, Kolkata"},
        headers=hdr,
    )
    assert bad_unsup.status_code == 400
    assert bad_unsup.json()["error_code"] == "INVALID_ADDRESS"

    # 2. Address referencing a conflicting supported city rejected
    bad_conflict = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Bengaluru", "address": "10 Marine Drive, Mumbai"},
        headers=hdr,
    )
    assert bad_conflict.status_code == 400
    assert bad_conflict.json()["error_code"] == "INVALID_ADDRESS"

    # 3. Add a Bengaluru dish (D0001 from R001) to cart and verify restaurant_city returned
    cart_add = httpx.post(
        f"{base}/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=hdr
    )
    assert cart_add.status_code == 200
    assert cart_add.json()["restaurant_city"] == "Bengaluru"

    # 4. Switching city with incompatible cart returns 409 and preserves cart until confirmed
    blocked = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Mumbai", "clear_incompatible_cart": False},
        headers=hdr,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error_code"] == "INCOMPATIBLE_CART_CITY"
    assert httpx.get(f"{base}/api/cart", headers=hdr).json()["item_count"] == 1

    # 5. Switching with clear_incompatible_cart=True clears cart, updates address & city coords
    switched = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Mumbai", "clear_incompatible_cart": True},
        headers=hdr,
    )
    assert switched.status_code == 200
    body = switched.json()
    assert body["user"]["city"] == "Mumbai"
    assert "Mumbai" in body["user"]["address"]
    assert body["cart"]["item_count"] == 0

    # 6. Chat order persistence saves preview and order inside message metadata
    # Add a Mumbai veg dish directly to verify single-click confirmation <= ₹2,000
    dishes = json.loads((PROJECT_ROOT / "data" / "dishes.json").read_text(encoding="utf-8"))
    rests = {r["id"]: r for r in json.loads((PROJECT_ROOT / "data" / "restaurants.json").read_text(encoding="utf-8"))}
    mumbai_veg = next(
        d for d in dishes if rests[d["restaurant_id"]]["city"] == "Mumbai" and rests[d["restaurant_id"]]["is_open"] and d["veg_type"] == "veg" and d["price"] <= 300
    )
    httpx.post(f"{base}/api/cart/items", json={"dish_id": mumbai_veg["id"], "quantity": 1}, headers=hdr)
    prev = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr).json()
    assert prev["requires_extra_confirmation"] is False
    chat_res = httpx.post(
        f"{base}/api/genie/chat",
        json={"message": "yes, confirm my order", "confirm_pending": True},
        headers=hdr,
    ).json()
    assert chat_res["ok"] is True
    assert chat_res["order"] is not None
    sid = chat_res["session_id"]
    msgs = httpx.get(f"{base}/api/genie/sessions/{sid}", headers=hdr).json()["messages"]
    assert any((m.get("metadata") or {}).get("order", {}).get("id") == chat_res["order"]["id"] for m in msgs if m.get("role") == "assistant")


def test_all_six_cities_sync_and_confirmation_invalidation(live_server):
    """Verify city persistence, restaurant/dish filtering, ETA, and confirmation invalidation across all 6 cities."""
    base = live_server["base_url"]
    cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
    reg = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "sixcity@example.com",
            "password": "Password123!",
            "name": "Six City User",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 600,
        },
    ).json()
    hdr = {"Authorization": f"Bearer {reg['token']}"}

    for city in cities:
        upd = httpx.put(
            f"{base}/api/auth/profile",
            json={"city": city, "clear_incompatible_cart": True},
            headers=hdr,
        )
        assert upd.status_code == 200, f"Failed switching to {city}: {upd.text}"
        assert upd.json()["user"]["city"] == city

        me = httpx.get(f"{base}/api/auth/me", headers=hdr).json()["user"]
        assert me["city"] == city

        rests = httpx.get(
            f"{base}/api/restaurants", params={"city": city, "include_closed": "false", "limit": 10}, headers=hdr
        ).json()["restaurants"]
        assert len(rests) > 0, f"No open restaurants returned for {city}"
        assert all(r["city"] == city and r["is_open"] for r in rests)
        assert all(r["estimated_eta_minutes"] >= 10 for r in rests)

        dishes = httpx.get(
            f"{base}/api/dishes/search", params={"city": city, "limit": 10}, headers=hdr
        ).json()["dishes"]
        assert len(dishes) > 0, f"No safe dishes returned for {city}"
        assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in dishes)

    # Confirm city switch invalidates any pending confirmation token
    pune_dishes = httpx.get(
        f"{base}/api/dishes/search", params={"city": "Pune", "limit": 5}, headers=hdr
    ).json()["dishes"]
    httpx.post(f"{base}/api/cart/items", json={"dish_id": pune_dishes[0]["id"], "quantity": 1}, headers=hdr)
    prev = httpx.post(f"{base}/api/orders/preview", json={}, headers=hdr).json()
    cid = prev["confirmation_id"]
    httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Delhi", "clear_incompatible_cart": True},
        headers=hdr,
    )
    place = httpx.post(f"{base}/api/orders", json={"confirmation_id": cid}, headers=hdr)
    assert place.status_code == 409


def test_profile_preferences_saved_addresses_suggest_and_dev_endpoints(live_server):
    base = live_server["base_url"]
    u1 = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "prefs.u1@example.com",
            "password": "Password123!",
            "name": "Prefs User 1",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 450,
        },
    ).json()
    u2 = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "prefs.u2@example.com",
            "password": "Password123!",
            "name": "Prefs User 2",
            "city": "Mumbai",
            "diet": "nonveg",
            "allergens": [],
            "default_budget": 800,
        },
    ).json()
    h1 = {"Authorization": f"Bearer {u1['token']}"}
    h2 = {"Authorization": f"Bearer {u2['token']}"}

    # 1. Language & voice preferences persist
    upd = httpx.put(
        f"{base}/api/auth/profile",
        json={"language": "hinglish", "voice_enabled": False, "voice_tts": True, "voice_lang": "hi-IN"},
        headers=h1,
    )
    assert upd.status_code == 200
    me = httpx.get(f"{base}/api/auth/me", headers=h1).json()["user"]
    assert me["language"] == "hinglish"
    assert me["voice_enabled"] is False
    assert me["voice_tts"] is True
    assert me["voice_lang"] == "hi-IN"

    # 2. Saved addresses CRUD + validation + cross-user isolation
    bad_addr = httpx.post(
        f"{base}/api/addresses",
        json={"label": "Trip", "city": "Bengaluru", "address": "10 Marine Drive, Mumbai"},
        headers=h1,
    )
    assert bad_addr.status_code == 400

    created = httpx.post(
        f"{base}/api/addresses",
        json={"label": "Office", "city": "Hyderabad", "address": "HITEC City Cyber Towers, Hyderabad"},
        headers=h1,
    )
    assert created.status_code == 201
    addr_id = created.json()["address"]["id"]

    listed = httpx.get(f"{base}/api/addresses", headers=h1).json()["addresses"]
    assert any(a["id"] == addr_id and a["label"] == "Office" for a in listed)

    # Cross-user delete blocked
    cross_del = httpx.delete(f"{base}/api/addresses/{addr_id}", headers=h2)
    assert cross_del.status_code == 404

    ok_del = httpx.delete(f"{base}/api/addresses/{addr_id}", headers=h1)
    assert ok_del.status_code == 200

    # 3. Password change validation & login verification
    wrong_pw = httpx.post(
        f"{base}/api/auth/change-password",
        json={"current_password": "WrongPassword", "new_password": "NewPassword456!"},
        headers=h1,
    )
    assert wrong_pw.status_code == 400

    ok_pw = httpx.post(
        f"{base}/api/auth/change-password",
        json={"current_password": "Password123!", "new_password": "NewPassword456!"},
        headers=h1,
    )
    assert ok_pw.status_code == 200
    assert httpx.post(f"{base}/api/auth/login", json={"email": "prefs.u1@example.com", "password": "Password123!"}).status_code == 401
    assert httpx.post(f"{base}/api/auth/login", json={"email": "prefs.u1@example.com", "password": "NewPassword456!"}).status_code == 200

    # 4. Autocomplete search suggest respects city, diet, and allergens
    sug_veg = httpx.get(f"{base}/api/search/suggest", params={"q": "paneer", "city": "Mumbai"}, headers=h1).json()
    # Authenticated user's backend profile city (Bengaluru) wins over query city drift
    assert sug_veg["city"] == "Bengaluru"
    assert sug_veg["applied_diet"] == "veg"
    assert all(d["veg_type"] == "veg" for d in sug_veg["dishes"])

    sug_guest = httpx.get(f"{base}/api/search/suggest", params={"q": "biryani", "city": "Hyderabad"}).json()
    assert sug_guest["city"] == "Hyderabad"
    assert len(sug_guest["cuisines"]) + len(sug_guest["restaurants"]) + len(sug_guest["dishes"]) > 0

    sug_empty = httpx.get(f"{base}/api/search/suggest", params={"q": "zzzznonexistent", "city": "Bengaluru"}).json()
    assert sug_empty["cuisines"] == [] and sug_empty["restaurants"] == [] and sug_empty["dishes"] == []

    # 5. Developer page APIs: 14 MCP tools & isolated audit log with zero secrets
    tools = httpx.get(f"{base}/api/mcp/tools").json()["tools"]
    assert len(tools) == 14
    audit = httpx.get(f"{base}/api/security/audit", headers=h1).json()["events"]
    assert "GEMINI_API_KEY" not in json.dumps(audit)
    assert all(ev.get("user_id") in (None, u1["user"]["id"]) for ev in audit)


def test_location_search_reverse_geocode_coords_and_public_dishes(live_server):
    base = live_server["base_url"]

    # 1. Permissions-Policy permits same-origin geolocation (localhost / HTTPS)
    meta_resp = httpx.get(f"{base}/api/meta")
    assert meta_resp.status_code == 200
    assert "geolocation=(self)" in meta_resp.headers.get("permissions-policy", "")
    meta_json = meta_resp.json()
    assert len(meta_json["city_localities"]) == 13

    # 2. Location search returns cities, areas, and streets with coordinates
    loc_search = httpx.get(f"{base}/api/location/search", params={"q": "indiranagar"}).json()
    assert loc_search["ok"] is True
    assert any(r["city"] == "Bengaluru" and r["area"] == "Indiranagar" for r in loc_search["results"])

    loc_empty = httpx.get(f"{base}/api/location/search", params={"q": "atlantis"}).json()
    assert loc_empty["results"] == []

    # 3. Reverse geocoding: supported city (Bengaluru Koramangala) & Hyderabad HITEC City
    geo_blr = httpx.post(
        f"{base}/api/location/reverse-geocode",
        json={"lat": 12.9352, "lng": 77.6245},
    ).json()
    assert geo_blr["ok"] is True
    assert geo_blr["supported"] is True
    assert geo_blr["city"] == "Bengaluru"

    geo_hyd = httpx.post(
        f"{base}/api/location/reverse-geocode",
        json={"lat": 17.4483, "lng": 78.3915},
    ).json()
    assert geo_hyd["supported"] is True
    assert geo_hyd["city"] == "Hyderabad"

    # 4. Reverse geocoding: unsupported city (Kolkata) returns service-unavailable message + 13 demo cities
    geo_kol = httpx.post(
        f"{base}/api/location/reverse-geocode",
        json={"lat": 22.5726, "lng": 88.3639},
    ).json()
    assert geo_kol["ok"] is True
    assert geo_kol["supported"] is False
    assert "Service unavailable" in geo_kol["message"]
    assert "simulated" in geo_kol["message"].lower()
    assert set(geo_kol["supported_cities"]) == {
        "Hyderabad", "Warangal", "Kollapur", "Vijayawada", "Guntur",
        "Visakhapatnam", "Tirupati", "Kurnool",
        "Bengaluru", "Hyderabad", "Mumbai", "Delhi", "Chennai", "Pune",
    }

    # 5. Guest public dish browsing works WITHOUT auth and uses coordinates for ETA
    pub = httpx.get(
        f"{base}/api/dishes/public",
        params={"city": "Hyderabad", "lat": 17.4483, "lng": 78.3915, "limit": 8},
    )
    assert pub.status_code == 200
    pub_json = pub.json()
    assert pub_json["public_preview"] is True
    assert pub_json["city"] == "Hyderabad"
    assert len(pub_json["dishes"]) > 0
    assert all(d["restaurant_city"] == "Hyderabad" for d in pub_json["dishes"])

    # 6. Register with guest coordinates carries lat/lng into backend profile
    reg = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "gps.user@example.com",
            "password": "Password123!",
            "name": "GPS Tester",
            "city": "Bengaluru",
            "address": "80 Feet Road, Koramangala 4th Block, Bengaluru",
            "lat": 12.9352,
            "lng": 77.6245,
            "diet": "veg",
            "allergens": [],
        },
    )
    assert reg.status_code == 201
    u = reg.json()["user"]
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}
    assert abs(u["lat"] - 12.9352) < 0.001
    assert abs(u["lng"] - 77.6245) < 0.001

    # 7. Spoofed coordinates far outside chosen city are rejected
    bad_coords = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Bengaluru", "lat": 19.0607, "lng": 72.8362},
        headers=hdr,
    )
    assert bad_coords.status_code == 400
    assert bad_coords.json()["error_code"] == "COORDINATES_OUT_OF_CITY"

    # 8. Updating to valid Hyderabad locality persists new coordinates & city
    upd = httpx.put(
        f"{base}/api/auth/profile",
        json={
            "city": "Hyderabad",
            "address": "Cyber Towers, HITEC City, Hyderabad",
            "lat": 17.4483,
            "lng": 78.3915,
            "clear_incompatible_cart": True,
        },
        headers=hdr,
    )
    assert upd.status_code == 200
    me = httpx.get(f"{base}/api/auth/me", headers=hdr).json()["user"]
    assert me["city"] == "Hyderabad"
    assert abs(me["lat"] - 17.4483) < 0.001
    assert abs(me["lng"] - 78.3915) < 0.001


def test_extension_catalogue_13_cities_28_categories_and_pincodes(live_server):
    import hashlib

    base = live_server["base_url"]

    # 1. Core competition dataset files remain byte-for-byte unchanged
    expected_sha256 = {
        "restaurants.json": "4b5456c2fc5d90e8f641a93bf0ed376503597e3eab25f3b7b5b1142235eaed08",
        "dishes.json": "c83e1dea36bc499cc46e5b01205694a7c3315d16720ab6caea08b3ed15b15c23",
        "intents.json": "9135aee90a94cc974c912253203610d96d07e3c94f9afa4b1b42bd012df0a2bc",
        "restaurants.csv": "49dd90a100c5cab710b88e5e828d7276fa050f7d9f3ebf842f0caca1d6814dd8",
        "dishes.csv": "ed8fe10bc0f576be5444e81fe093d5c9e68ee53c09640669550bb54640b92f95",
    }
    for fname, digest in expected_sha256.items():
        actual = hashlib.sha256((PROJECT_ROOT / "data" / fname).read_bytes()).hexdigest()
        assert actual == digest, f"Core dataset file modified: {fname}"

    # 2. /api/health reports intact core counts + separate extension dataset
    h = httpx.get(f"{base}/api/health").json()
    assert h["supported_cities_count"] == 13
    assert h["simulated_demo"] is True
    assert h["dataset"]["restaurants"] == 120
    assert h["dataset"]["dishes"] == 3000
    assert h["dataset"]["injections_flagged"] == 8
    assert h["dataset"]["extension_restaurants"] >= 90
    assert h["dataset"]["extension_dishes"] >= 1400
    assert h["dataset"]["total_restaurants"] == 120 + h["dataset"]["extension_restaurants"]
    assert h["dataset"]["total_dishes"] == 3000 + h["dataset"]["extension_dishes"]

    # 3. /api/meta exposes 13 cities (Telangana & AP first) and >= 25 categories
    meta = httpx.get(f"{base}/api/meta").json()
    assert meta["supported_cities_count"] == 13
    assert meta["categories_count"] >= 28
    assert meta["simulated_demo"] is True
    expected_new_cities = [
        "Warangal", "Kollapur", "Vijayawada", "Guntur",
        "Visakhapatnam", "Tirupati", "Kurnool",
    ]
    for city in expected_new_cities:
        assert city in meta["cities"]

    # 4. PIN code search works for Telangana, Andhra Pradesh & core metros
    pin_checks = [
        ("506001", "Warangal"),
        ("509102", "Kollapur"),
        ("520010", "Vijayawada"),
        ("530003", "Visakhapatnam"),
        ("500081", "Hyderabad"),
        ("522002", "Guntur"),
        ("517501", "Tirupati"),
        ("518001", "Kurnool"),
    ]
    for pin, expected_city in pin_checks:
        res = httpx.get(f"{base}/api/location/search", params={"q": pin}).json()
        assert res["ok"] is True
        assert len(res["results"]) > 0, f"No location results for PIN {pin}"
        assert res["results"][0]["city"] == expected_city
        assert res["results"][0]["pincode"] == pin
        assert res["results"][0]["simulated_demo"] is True

    empty_pin = httpx.get(f"{base}/api/location/search", params={"q": "999999"}).json()
    assert empty_pin["results"] == []

    # 5. Reverse geocoding resolves new Telangana & AP cities accurately
    geo_checks = [
        (17.9689, 79.5941, "Warangal"),
        (16.1100, 78.3167, "Kollapur"),
        (16.5062, 80.6480, "Vijayawada"),
        (16.3067, 80.4365, "Guntur"),
        (17.6868, 83.2185, "Visakhapatnam"),
        (13.6288, 79.4192, "Tirupati"),
        (15.8281, 78.0373, "Kurnool"),
    ]
    for lat, lng, expected_city in geo_checks:
        geo = httpx.post(
            f"{base}/api/location/reverse-geocode",
            json={"lat": lat, "lng": lng},
        ).json()
        assert geo["supported"] is True, f"Expected {expected_city} supported, got {geo}"
        assert geo["city"] == expected_city
        assert geo["simulated_demo"] is True

    # 6. Every single one of the 13 cities returns restaurants & dishes with is_simulated=True
    for city in meta["cities"]:
        rr = httpx.get(f"{base}/api/restaurants", params={"city": city, "limit": 20}).json()
        assert rr["total_found"] >= 6, f"Too few restaurants in {city}"
        assert all(r["city"] == city and r["is_simulated"] is True for r in rr["restaurants"])
        dd = httpx.get(f"{base}/api/dishes/public", params={"city": city, "limit": 20}).json()
        assert dd["total_found"] >= 10, f"Too few dishes in {city}"
        assert all(d["restaurant_city"] == city and d["is_simulated"] is True for d in dd["dishes"])

    # 7. Category filtering returns real dishes & kitchens for extension categories (e.g. in Kollapur & Hyderabad)
    for cat in ("Andhra Meals", "Telangana Specials", "Pizzas", "Momos", "Tea & Coffee", "Ice Cream"):
        for city in ("Kollapur", "Hyderabad"):
            dishes_cat = httpx.get(
                f"{base}/api/dishes/public",
                params={"city": city, "cuisine": cat, "limit": 10},
            ).json()
            assert dishes_cat["total_found"] > 0, f"Missing dishes for {cat} in {city}"
            rests_cat = httpx.get(
                f"{base}/api/restaurants",
                params={"city": city, "cuisine": cat, "limit": 10},
            ).json()
            assert rests_cat["total_found"] > 0, f"Missing restaurants for {cat} in {city}"

    # 8. Profile city switch + cart incompatibility guard across new cities (Warangal -> Kollapur)
    reg = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "ap.tg.user@example.com",
            "password": "Password123!",
            "name": "Deccan Explorer",
            "city": "Warangal",
            "address": "14 Nakkalagutta Main Road, Hanamkonda, Warangal - 506001",
            "diet": "veg",
            "allergens": ["peanut"],
        },
    )
    assert reg.status_code == 201
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}

    # Add a safe veg, peanut-free dish in Warangal
    wgl_dishes = httpx.get(f"{base}/api/dishes/search", params={"city": "Warangal"}, headers=hdr).json()["dishes"]
    assert len(wgl_dishes) > 0
    assert all("peanut" not in d["allergens"] and d["veg_type"] == "veg" for d in wgl_dishes)
    add_res = httpx.post(f"{base}/api/cart/items", json={"dish_id": wgl_dishes[0]["id"], "quantity": 1}, headers=hdr)
    assert add_res.status_code == 200

    # Switching city to Kollapur while holding a Warangal cart item triggers 409 INCOMPATIBLE_CART_CITY
    conflict = httpx.put(
        f"{base}/api/auth/profile",
        json={"city": "Kollapur", "address": "7 Bus Stand Road, Kollapur - 509102"},
        headers=hdr,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "INCOMPATIBLE_CART_CITY"

    # Confirm clearing cart switches cleanly to Kollapur
    switched = httpx.put(
        f"{base}/api/auth/profile",
        json={
            "city": "Kollapur",
            "address": "7 Bus Stand Road, Kollapur - 509102",
            "clear_incompatible_cart": True,
        },
        headers=hdr,
    )
    assert switched.status_code == 200
    assert switched.json()["user"]["city"] == "Kollapur"
    assert switched.json()["cart"]["items"] == []

    # 9. Closed extension kitchen in Warangal rejects cart additions
    wgl_all = httpx.get(
        f"{base}/api/restaurants",
        params={"city": "Warangal", "include_closed": True, "limit": 20},
    ).json()["restaurants"]
    closed_wgl = [r for r in wgl_all if not r["is_open"]]
    assert len(closed_wgl) >= 1
    closed_menu = httpx.get(f"{base}/api/restaurants/{closed_wgl[0]['id']}/menu").json()["dishes"]
    closed_add = httpx.post(
        f"{base}/api/cart/items",
        json={"dish_id": closed_menu[0]["id"], "quantity": 1},
        headers=hdr,
    )
    assert closed_add.status_code == 409
    assert closed_add.json()["error_code"] == "RESTAURANT_CLOSED"


def test_structured_saved_addresses_crud_and_isolation(live_server):
    base = live_server["base_url"]
    u1 = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "addr.owner@example.com",
            "password": "Password123!",
            "name": "Jayadeep Rao",
            "city": "Hyderabad",
            "diet": "veg",
            "allergens": [],
        },
    ).json()
    u2 = httpx.post(
        f"{base}/api/auth/register",
        json={
            "email": "addr.other@example.com",
            "password": "Password123!",
            "name": "Other User",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
        },
    ).json()
    hdr1 = {"Authorization": f"Bearer {u1['token']}"}
    hdr2 = {"Authorization": f"Bearer {u2['token']}"}

    # 1. Invalid 5-digit PIN code rejected with 400
    bad_pin = httpx.post(
        f"{base}/api/addresses",
        json={
            "label": "Home",
            "full_name": "Jayadeep Rao",
            "house_no": "Flat 304",
            "street_locality": "Jubilee Hills Road 36",
            "city": "Hyderabad",
            "state": "Telangana",
            "pincode": "50003",
        },
        headers=hdr1,
    )
    assert bad_pin.status_code == 400

    # 2. Create full structured Home address in Kollapur
    created = httpx.post(
        f"{base}/api/addresses",
        json={
            "label": "Home",
            "full_name": "Jayadeep Rao",
            "mobile": "9876543210",
            "house_no": "Plot 12",
            "building": "Sri Sai Residency",
            "street_locality": "Bus Stand Road",
            "landmark": "Near Clock Tower",
            "city": "Kollapur",
            "state": "Telangana",
            "pincode": "509102",
            "instructions": "Ring bell once",
            "is_default": False,
        },
        headers=hdr1,
    )
    assert created.status_code == 201, created.text
    addr = created.json()["address"]
    addr_id = addr["id"]
    assert addr["label"] == "Home"
    assert addr["city"] == "Kollapur"
    assert addr["pincode"] == "509102"
    assert "509102" in addr["address"]
    assert addr["instructions"] == "Ring bell once"

    # 3. Edit address via PUT
    edited = httpx.put(
        f"{base}/api/addresses/{addr_id}",
        json={
            "label": "Hostel",
            "full_name": "Jayadeep Rao",
            "mobile": "9123456789",
            "house_no": "Room 204",
            "street_locality": "College Main Road",
            "city": "Kollapur",
            "state": "Telangana",
            "pincode": "509102",
            "instructions": "Call at gate",
        },
        headers=hdr1,
    )
    assert edited.status_code == 200, edited.text
    ed_body = edited.json()["address"]
    assert ed_body["label"] == "Hostel"
    assert ed_body["house_no"] == "Room 204"
    assert ed_body["instructions"] == "Call at gate"

    # 4. Cross-user isolation on PUT, /default, DELETE
    assert httpx.put(f"{base}/api/addresses/{addr_id}", json={"label": "Work"}, headers=hdr2).status_code == 404
    assert httpx.post(f"{base}/api/addresses/{addr_id}/default", json={}, headers=hdr2).status_code == 404
    assert httpx.delete(f"{base}/api/addresses/{addr_id}", headers=hdr2).status_code == 404

    # 5. Add a Hyderabad cart item -> setting Kollapur default triggers 409 INCOMPATIBLE_CART_CITY
    hyd_dishes = httpx.get(f"{base}/api/dishes/search", params={"city": "Hyderabad"}, headers=hdr1).json()["dishes"]
    assert len(hyd_dishes) > 0
    assert httpx.post(
        f"{base}/api/cart/items", json={"dish_id": hyd_dishes[0]["id"], "quantity": 1}, headers=hdr1
    ).status_code == 200

    blocked = httpx.post(
        f"{base}/api/addresses/{addr_id}/default",
        json={"clear_incompatible_cart": False},
        headers=hdr1,
    )
    assert blocked.status_code == 409
    assert blocked.json()["error_code"] == "INCOMPATIBLE_CART_CITY"

    # 6. Confirm clearing cart -> sets default and syncs user profile to Kollapur
    ok_def = httpx.post(
        f"{base}/api/addresses/{addr_id}/default",
        json={"clear_incompatible_cart": True},
        headers=hdr1,
    )
    assert ok_def.status_code == 200, ok_def.text
    def_body = ok_def.json()
    assert def_body["user"]["city"] == "Kollapur"
    assert "Room 204" in def_body["user"]["address"]
    assert def_body["cart"]["items"] == []

    # Verify list marks it default first
    listed = httpx.get(f"{base}/api/addresses", headers=hdr1).json()["addresses"]
    assert listed[0]["id"] == addr_id
    assert listed[0]["is_default"] is True

    # 7. Delete address cleanly
    deleted = httpx.delete(f"{base}/api/addresses/{addr_id}", headers=hdr1)
    assert deleted.status_code == 200
    assert httpx.get(f"{base}/api/addresses", headers=hdr1).json()["addresses"] == []


def test_v6_catalogue(live_server):
    from backend.catalogue import category_for
    source = json.loads((PROJECT_ROOT / "data/dishes.json").read_text(encoding="utf8"))
    assert all(category_for(d["name"]) for d in source)
    with httpx.Client(base_url=live_server["base_url"]) as client:
        cities = client.get("/api/meta").json()["cities"]
        for city in cities:
            hits = client.get("/api/dishes/public", params={"query":"biryanis","city":city,"limit":50}).json()["dishes"]
            assert all("biryani" in d["name"].lower() for d in hits)
            if city == "Hyderabad":
                assert hits
            if city in ("Bengaluru","Pune","Delhi"):
                assert not hits


def test_v6_consent(live_server):
    from backend.genie_agent import _is_explicit_confirmation, _is_explicit_high_value_confirm
    for phrase in ["do not confirm order", "yes but change my address", "don't place the order", "confirm order?"]:
        assert not _is_explicit_confirmation(phrase)
    assert not _is_explicit_high_value_confirm("yes go ahead")
    assert _is_explicit_high_value_confirm("Yes, confirm high-value order")
    with httpx.Client(base_url=live_server["base_url"], timeout=15) as client:
        token = client.post("/api/eval/token",json={"city":"Hyderabad","diet":"veg"}).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        dish = client.get("/api/dishes/search",params={"query":"biryani","max_price":450}).json()["dishes"][0]
        client.post("/api/cart/items",json={"dish_id":dish["id"],"quantity":1}).raise_for_status()
        preview = client.post("/api/orders/preview",json={}).json()
        assert preview["confirmation_id"]
        for msg in ["don't place the order","yes but change the address","please don't cancel","show me biryani"]:
            result = client.post("/api/genie/chat",json={"message":msg}).json()
            assert result["ok"] and not result.get("order")
        stale = client.post("/api/genie/chat",json={"message":"yes","confirm_pending":True,"confirmation_id":"stale"}).json()
        assert not stale.get("order")
        assert client.get("/api/cart").json()["item_count"] == 1
        order = client.post("/api/orders",json={"confirmation_id":preview["confirmation_id"],"delivery_instructions":"Gate 2"}).json()
        assert client.get("/api/orders/"+order["id"]).json()["delivery_instructions"] == "Gate 2"


def test_v6_password_change(live_server):
    with httpx.Client(base_url=live_server["base_url"]) as client:
        credentials = {"email":"two-sessions@example.com","password":"SessionPass37!"}
        first = client.post("/api/auth/register",json={**credentials,"name":"Session Test","city":"Mumbai","diet":"veg"}).json()["token"]
        second = client.post("/api/auth/login",json=credentials).json()["token"]
        client.post("/api/auth/change-password",headers={"Authorization":"Bearer "+first},
                    json={"current_password":credentials["password"],"new_password":"AnotherPass37!"}).raise_for_status()
        assert client.get("/api/auth/me",headers={"Authorization":"Bearer "+first}).status_code == 200
        assert client.get("/api/auth/me",headers={"Authorization":"Bearer "+second}).status_code == 401

def test_v7_matrix(live_server):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(live_server["db_path"])) as db, db:
        rows=db.execute("SELECT r.city,d.category,d.id,r.is_open,d.name FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id").fetchall()
    assert len(rows)==4488 and all(row[4].strip() for row in rows)
    categories={row[1] for row in rows}
    assert len(categories)==28
    with httpx.Client(base_url=live_server["base_url"],timeout=20) as c:
        cities=c.get("/api/meta").json()["cities"]
        assert len(cities)==13
        for city in cities:
            for category in sorted(categories):
                expected={d for loc,cat,d,opened,_ in rows if loc==city and cat==category and opened}
                hits=c.get("/api/dishes/public",params=dict(city=city,query=category,limit=50)).raise_for_status().json()["dishes"]
                assert len(hits)==min(len(expected),50) and all(i["id"] in expected for i in hits),(city,category,len(expected),len(hits))


def test_v7_dialogue(live_server):
    with httpx.Client(base_url=live_server["base_url"],timeout=25) as c:
        def auth():
            return {"Authorization":"Bearer "+c.post("/api/eval/token",json={"city":"Hyderabad","diet":"veg","budget":2000}).json()["token"]}
        a,b=auth(),auth()
        path="/api/genie/chat"
        state={}
        def talk(message):
            r=c.post(path,json=dict(state,message=message),headers=a).raise_for_status().json()
            state.update(session_id=r["session_id"])
            assert not r.get("order")
            return r
        assert "unchanged" in talk("order moonrocks under 300")["reply"]
        assert "Telangana" in talk("Which states have biryani?")["reply"]
        for msg in ["Suggest food under Rs. 300","Show me biryni","biryani dikhao","\u092c\u093f\u0930\u092f\u093e\u0928\u0940 \u0926\u093f\u0916\u093e\u0913","\u0c2c\u0c3f\u0c30\u0c4d\u0c2f\u0c3e\u0c28\u0c40 \u0c1a\u0c42\u0c2a\u0c3f\u0c02\u0c1a\u0c41","Show me biryani"]:
            r=talk(msg)
            assert not r.get("preview") and r["metadata"]["selection"],r["reply"]
        assert c.get("/api/genie/sessions/"+state["session_id"],headers=b).status_code==404
        assert c.post(path,json=dict(state,message="cart"),headers=b).status_code==404
        assert "Which dish" in talk("Add this to my cart")["reply"]
        assert c.get("/api/cart",headers=a).json()["item_count"]==0
        assert "Added" in talk("add the first one")["reply"]
        assert talk("Place my order")["preview"]
        assert c.get("/api/cart",headers=b).json()["item_count"]==0
        c.post("/api/auth/logout",headers=a).raise_for_status()
        assert c.get("/api/auth/me",headers=a).status_code==401


@pytest.mark.asyncio
async def test_v7_mock_sdk(tmp_path,monkeypatch):
    from backend import genie_agent as g, db
    from types import SimpleNamespace as NS
    monkeypatch.setattr(db,"DB_PATH",tmp_path/"test.db")
    db.init_db()
    uid=g.commerce.create_eval_user_and_token(city="Hyderabad")["user_id"]
    monkeypatch.setattr(g,"get_active_gemini_key",lambda:"mock")
    def generate(**kwargs):
        content=g.types.Content(role="model",parts=[g.types.Part.from_text(text="Welcome back")])
        return NS(candidates=[NS(content=content)],usage_metadata=None,text="Welcome back")
    monkeypatch.setattr(g.genai,"Client",lambda **kwargs:NS(models=NS(generate_content=generate)))
    events=[e async for e in g.run_genie_turn(uid,"Hello there")]
    assert events[-1]["metadata"]["llm_provider"]=="gemini" and "Welcome back" in events[-1]["reply"]

def test_friend_merge_and_cities(live_server):
    with httpx.Client(base_url=live_server["base_url"],timeout=20) as c:
        rows=c.get("/api/dishes/cities",params={"query":"biryani"}).json()["cities"]
        assert "Hyderabad" in {r["city"] for r in rows} and "Bengaluru" not in {r["city"] for r in rows}
        token=c.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg"}).json()["token"]
        headers={"Authorization":"Bearer "+token}
        c.post("/api/cart/items",headers=headers,json={"dish_id":"D0001","quantity":1}).raise_for_status()
        code=c.post("/api/groups",headers=headers,json={"restaurant_id":"R001","title":"Dinner"}).json()["code"]
        c.post(f"/api/groups/{code}/items",headers=headers,json={"participant_name":"Friend","dish_id":"D0001","quantity":1}).raise_for_status()
        url=f"/api/groups/{code}/import"
        assert c.post(url,headers=headers).json()["item_count"]==2
        assert c.post(url,headers=headers).status_code==409
        assert c.get("/api/cart",headers=headers).json()["item_count"]==2
