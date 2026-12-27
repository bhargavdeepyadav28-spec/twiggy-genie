import asyncio
from backend import db, genie_agent as ga, cart_chat

def test_three_users(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app); users = []
    for n in "abc":
        r = c.post("/api/auth/register", json={"name":"User"+n,"email":n+"@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()
        users.append((r["user"]["id"], {"Authorization":"Bearer "+r["token"]}))
    (a, ha), (b, hb), (d, hd) = users
    dish = ga.commerce.search_dishes(a, query="biryani")["dishes"][0]
    ga.commerce.add_to_cart(a, dish["id"], 1)
    sids = {}
    def say(u, msg):
        async def go(): return [e async for e in ga.run_genie_turn(u, msg, session_id=sids.get(u))]
        r = asyncio.run(go())[-1]; sids[u] = r["session_id"]; return r
    code = say(a, "create a group order")["reply"].split("Code: ")[1].split(".")[0]
    for u, h in ((b, hb), (d, hd)):
        say(u, "join group " + code)
        c.post(f"/api/groups/{code}/items", headers=h, json={"participant_name":"Sam","dish_id":dish["id"],"quantity":1})
    assert say(a, "how much should each person pay?")["reply"].count("Sam:") == 2
    assert "now × 2" in say(b, "change my quantity to two")["reply"]
    assert "Removed" in say(d, "remove my item")["reply"]
    assert "each" in say(a, "how much should each person pay?")["reply"]
    assert "host" in say(b, "add everyone's food to my cart")["reply"].lower()
    say(a, "add everyone's food to my cart"); say(a, "add everyone's food to my cart")
    assert ga.commerce.view_cart(a)["items"][0]["quantity"] == 3
    assert say(a, "proceed with group checkout")["preview"]
    assert say(a, "confirm my order")["order"]["id"]
    tracked = c.get(f"/api/groups/{code}",headers=hb).json()["tracking"]
    assert set(tracked)=={"id","status","minutes"}
    assert "members" not in c.get(f"/api/groups/{code}").json()
    assert tracked["id"] in say(b,"track our group order")["reply"]
    for text, op in {"rendu chey":"set","inkokati add chey":"inc","okati remove chey":"dec","idhi vaddu":"delete","do kar do":"set","ek aur add karo":"inc","ek hata do":"dec","sasta wala dikhao":"cheaper","cart lo em unnayi":"show"}.items():
        assert cart_chat.parse(text)[0] == op, text
