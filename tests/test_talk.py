import asyncio, pytest
from backend import db, talk, genie_agent as ga

@pytest.mark.parametrize("text,op", [("total entha?","total"),("what is my final total","total"),("how much will it cost including delivery","total"),
 ("kitna hua","total"),("which cities have biryani","cities"),("which city sells dosa?","cities"),("second dhi entha","price"),("price of the first one","price"),
 ("third one kitna","price"),("which is cheapest","rank"),("which restaurant delivers fastest","rank"),("which one is better","rank"),
 ("why did you recommend this","why"),("show me something else","else"),("aur kuch dikhao","else")])
def test_questions(text, op):
    assert talk.parse(text)[0] == op

@pytest.mark.parametrize("text", ["show me dosa","confirm my order","cancel my order","track my order","yes","what is the cheapest dosa available"])
def test_not_questions(text):
    assert talk.parse(text) is None

def test_conversation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    from fastapi.testclient import TestClient
    from backend.main import app
    uid = TestClient(app).post("/api/auth/register", json={"name":"Test","email":"a@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()["user"]["id"]
    sid = None
    def say(msg):
        nonlocal sid
        async def go(): return [e async for e in ga.run_genie_turn(uid, msg, session_id=sid)]
        r = asyncio.run(go())[-1]; sid = r["session_id"]; return r
    say("show me dosa")
    assert "₹" in say("second dhi entha?")["reply"]
    say("rendu kavali"); say("cart lo pettu")
    assert [i["quantity"] for i in ga.commerce.view_cart(uid)["items"]] == [2]
    assert "Total ₹" in say("total entha?")["reply"]
    assert "Hyderabad" in say("which cities have biryani?")["reply"]
    assert say("place my order")["preview"]
    assert say("confirm my order")["order"]["id"]
    assert say("na order ekkada undi?")["order"]["tracking"]
