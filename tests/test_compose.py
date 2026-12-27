import asyncio, pytest
from backend import db, compose, genie_agent as ga

@pytest.mark.parametrize("text", ["confirm my order and add it", "add it and place my order", "yes", "show me dosa and idli"])
def test_checkout_and_search_text_is_never_split(text):
    assert len(compose.split(text)) == 1

def test_correction_conversation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    from fastapi.testclient import TestClient
    from backend.main import app
    uid = TestClient(app).post("/api/auth/register", json={"name":"Test","email":"a@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()["user"]["id"]
    sid = None
    def say(msg):
        nonlocal sid
        async def go(): return [e async for e in ga.run_genie_turn(uid, msg, session_id=sid)]
        events = asyncio.run(go()); sid = events[-1].get("session_id", sid); return events[-1]["reply"]
    qty = lambda: [i["quantity"] for i in ga.commerce.view_cart(uid)["items"]]
    say("show me dosa"); say("Second option bagundhi"); say("add it to my cart")
    say("make it two"); say("Wait, make it one"); assert qty() == [1]
    say("add 2 more and then what is my total"); assert qty() == [3]
    assert "₹" in say("Delivery charges tho kalipi entha?")
    stored = [m["content"] for m in ga.get_chat_messages(uid, sid) if m["role"] == "user"]
    assert "Wait, make it one" in stored and "add 2 more and then what is my total" in stored
