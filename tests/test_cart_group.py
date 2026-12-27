import asyncio
from backend import db, genie_agent as ga

def test_cart_commands_and_group_permissions(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    def user(mail):
        r = c.post("/api/auth/register", json={"name":"Test","email":mail,"password":"Passw0rd!23","city":"Hyderabad"}).json()
        return r["user"]["id"], {"Authorization": "Bearer " + r["token"]}
    (host, h), (_, other) = user("h@example.com"), user("o@example.com")
    dish = ga.commerce.search_dishes(host, query="biryani")["dishes"][0]
    ga.commerce.add_to_cart(host, dish["id"], 1)
    sid = None
    def say(msg):
        nonlocal sid
        async def go(): return [e async for e in ga.run_genie_turn(host, msg, session_id=sid)]
        sid = asyncio.run(go())[-1]["session_id"]
        return [i["quantity"] for i in ga.commerce.view_cart(host)["items"]]
    assert say("make it two") == [2]
    assert say("make it two") == [2]
    assert say("add two more") == [4]
    assert say("remove one") == [3]
    assert say("double it") == [6]
    assert say("i only need one") == [1]
    assert say("i don't want this") == []
    g = c.post("/api/groups", headers=h, json={"restaurant_id": dish["restaurant_id"]}).json()
    url = f"/api/groups/{g['code']}/items"
    item = c.post(url, headers=h, json={"participant_name":"Host","dish_id":dish["id"],"quantity":1}).json()["items"][0]["item_id"]
    assert c.put(f"{url}/{item}?quantity=0", headers=other).status_code == 403
    assert c.put(f"{url}/{item}?quantity=3", headers=h).json()["items"][0]["quantity"] == 3
