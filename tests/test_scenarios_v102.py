"""Offline end-to-end conversations added in v10.2."""
import asyncio, re, pytest
from fastapi.testclient import TestClient
from backend import db, main, genie_agent as ga
from backend.main import app


@pytest.fixture
def chat(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "s.db")
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "")
    db.init_db()
    main._limits.clear()
    uid = TestClient(app).post("/api/auth/register", json={"name": "S", "email": "s@example.com",
                               "password": "Passw0rd!23", "city": "Hyderabad"}).json()["user"]["id"]
    state = {"sid": None}

    def say(text):
        async def go():
            return [e async for e in ga.run_genie_turn(uid, text, session_id=state["sid"])]
        last = asyncio.run(go())[-1]
        state["sid"] = last.get("session_id", state["sid"])
        return last.get("reply", "")
    say.cart = lambda: [i["quantity"] for i in ga.commerce.view_cart(uid)["items"]]
    say.orders = lambda: ga.commerce.list_orders(uid)
    return say


@pytest.mark.parametrize("dish", ["dosa", "paneer", "biryani", "idli", "noodles"])
@pytest.mark.parametrize("which", ["first", "second", "the third one"])
def test_add_two_then_choose(chat, dish, which):
    chat(f"show me {dish}")
    ask = chat("add two")
    assert "which" in ask.lower() and chat.cart() == []
    offered = len(ask.split(":")[1].split(","))
    chat(which)
    # "third" must add nothing when only two dishes were offered.
    assert chat.cart() == ([] if "third" in which and offered < 3 else [2])


@pytest.mark.parametrize("dish", ["dosa", "paneer", "biryani", "idli", "noodles"])
def test_add_after_spice_question(chat, dish):
    chat(f"show me {dish}")
    chat("tell me about the second one")
    assert "spice level" in chat("is it spicy?")
    chat("add two")
    assert chat.cart() == [2]


@pytest.mark.parametrize("text", ["what do you recommend for dinner", "suggest lunch", "something filling",
    "suggest a meal under 300", "I had biryani yesterday. Suggest something different",
    "suggest veg dinner", "suggest a light meal", "recommend a spicy lunch"])
def test_meals_are_not_drinks(chat, text):
    assert not re.search(r"\b(chai|coffee|juice|lassi|shake|ice cream|cake)\b", chat(text), re.I)


@pytest.mark.parametrize("text", ["something healthier", "which is healthy?"])
def test_no_invented_nutrition(chat, text):
    assert "no nutrition data" in chat(text)


def test_order_only_after_confirmation(chat):
    chat("show me dosa")
    chat("add the first one")
    chat("place my order")
    assert not chat.orders()
    chat("yes, confirm my order")
    assert len(chat.orders()) == 1
    chat("track my order")
    print("CANCEL:", chat("cancel my order"))
    print("THEN:", chat("yes cancel it"), chat.orders()[0]["status"])
