import asyncio, pytest
from backend import db, reorder, genie_agent as ga

@pytest.mark.parametrize("text", ["reorder my previous meal", "Yesterday order chesindhi malli kavali", "pichla order dobara bhejo", "same order as last time"])
def test_reorder_wording(text):
    assert reorder.matches(text)

@pytest.mark.parametrize("text", ["don't reorder", "reorder vaddu", "cancel my last order again", "show my last order"])
def test_reorder_negations(text):
    assert not reorder.matches(text)

def test_reorder_never_places(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    from fastapi.testclient import TestClient
    from backend.main import app
    uid = TestClient(app).post("/api/auth/register", json={"name":"Test","email":"a@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()["user"]["id"]
    sid = None
    def say(msg):
        nonlocal sid
        async def go(): return [e async for e in ga.run_genie_turn(uid, msg, session_id=sid)]
        events = asyncio.run(go()); sid = events[-1].get("session_id", sid); return events[-1]
    assert "no previous order" in say("reorder my last meal")["reply"]
    ga.commerce.add_to_cart(uid, ga.commerce.search_dishes(uid, query="dosa")["dishes"][0]["id"], 2)
    say("place my order"); say("confirm my order")
    assert say("Yesterday order chesindhi malli kavali")["preview"]
    assert len(ga.commerce.list_orders(uid)) == 1
    assert "unchanged" in say("reorder my last meal")["reply"]
    assert say("confirm my order")["preview"]
    assert len(ga.commerce.list_orders(uid)) == 1
    say("confirm my order")
    assert len(ga.commerce.list_orders(uid)) == 2
