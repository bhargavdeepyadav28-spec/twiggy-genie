"""Isolation and session checks using throwaway accounts."""
import pytest
from fastapi.testclient import TestClient
from backend import commerce, db, main, security


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "s.db")
    db.init_db()
    main._limits.clear()
    return TestClient(main.app)


def register(client, name):
    r = client.post("/api/auth/register", json={"name": name, "email": f"{name}@example.com",
                    "password": "Passw0rd!23", "city": "Hyderabad"}).json()
    client.cookies.clear()
    return r["user"]["id"], {"Authorization": f"Bearer {r.get('token') or r.get('access_token')}"}


def test_private_routes_need_login(client):
    for path in ("/api/cart", "/api/orders"):
        assert client.get(path).status_code == 401
    assert client.post("/mcp", json={}).status_code == 401


def test_orders_are_private_and_logout_revokes(client):
    a, ha = register(client, "alice")
    b, hb = register(client, "bob")
    dish = commerce.search_dishes(a, query="dosa", limit=1)["dishes"][0]
    commerce.add_to_cart(a, dish["id"], 1)
    assert client.get("/api/cart", headers=hb).json()["items"] == []
    assert client.get("/api/orders", headers=ha).status_code == 200
    client.post("/api/auth/logout", headers=ha)
    assert client.get("/api/cart", headers=ha).status_code == 401


def preview(uid):
    dish = commerce.search_dishes(uid, query="dosa", limit=1)["dishes"][0]
    commerce.add_to_cart(uid, dish["id"], 1)
    return dish, commerce.preview_order(uid)["confirmation_id"]


def test_confirmation_is_owned_and_single_use(client):
    a, _ = register(client, "alice")
    b, _ = register(client, "bob")
    _, cid = preview(a)
    with pytest.raises(commerce.CommerceError):
        commerce.place_order(b, cid)
    commerce.place_order(a, cid)
    try:
        commerce.place_order(a, cid)  # may replay the same receipt or refuse
    except commerce.CommerceError:
        pass
    assert len(commerce.list_orders(a)) == 1


def test_cart_edit_invalidates_preview(client):
    a, _ = register(client, "alice")
    dish, cid = preview(a)
    commerce.add_to_cart(a, dish["id"], 1)
    with pytest.raises(commerce.CommerceError):
        commerce.place_order(a, cid)


def test_password_change_and_expiry_end_sessions(client):
    a, first = register(client, "alice")
    second = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Passw0rd!23"}).json()
    client.cookies.clear()
    second = {"Authorization": f"Bearer {second.get('token') or second.get('access_token')}"}
    client.post("/api/auth/change-password", headers=first,
                json={"current_password": "Passw0rd!23", "new_password": "N3wPassw0rd!45"})
    assert client.get("/api/cart", headers=second).status_code == 401
    expired = security.create_access_token(a, "alice@example.com", expire_hours=-1)
    assert client.get("/api/cart", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_login_is_rate_limited(client):
    bad = {"email": "nobody@example.com", "password": "wrong-password"}
    codes = [client.post("/api/auth/login", json=bad).status_code for _ in range(35)]
    assert 429 in codes


def test_eval_token_normalizes_plural_allergen(client, monkeypatch):
    monkeypatch.setenv("JUDGING_MODE", "true")
    r = client.post("/api/eval/token", json={"diet": "veg", "allergens": ["peanuts"],
                    "city": "Hyderabad", "budget": 500})
    assert r.status_code == 200 and r.json()["token"]
    dishes = commerce.search_dishes(r.json()["user_id"], limit=50)["dishes"]
    assert dishes and not any("peanut" in d["allergens"] for d in dishes)
