import asyncio
import pytest
from backend import db, commerce, genie_agent

def test_milder_swap(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DB_PATH",tmp_path/"test.db")
    monkeypatch.setattr(genie_agent,"get_active_gemini_key",lambda:"")
    db.init_db()
    uid=commerce.create_eval_user_and_token(city="Bengaluru",diet="veg",budget=2000)["user_id"]
    for d in commerce.search_dishes(uid,query="paneer",limit=50)["dishes"]:
        candidates=commerce.get_menu(uid,d["restaurant_id"])["dishes"]
        if any(x["spice_level"]<d["spice_level"] for x in candidates):
            break
    else:
        pytest.fail("No test fixture with a milder alternative")
    commerce.add_to_cart(uid,d["id"],1)
    async def run():
        return [event async for event in genie_agent.run_genie_turn(uid,"swap the paneer for something less spicy")]
    reply=asyncio.run(run())[-1]
    assert commerce.view_cart(uid)["items"][0]["spice_level"]<d["spice_level"],reply["reply"]
    assert reply.get("preview")
    assert not commerce.list_orders(uid)

def test_strict_budget(tmp_path,monkeypatch):
    monkeypatch.setenv("ENFORCE_PROFILE_BUDGET","1")
    monkeypatch.setattr(db,"DB_PATH",tmp_path/"test.db")
    db.init_db()
    uid=commerce.create_eval_user_and_token(city="Hyderabad",diet="veg",budget=5)["user_id"]
    dish=commerce.search_dishes(uid,query="dosa")["dishes"][0]
    commerce.add_to_cart(uid,dish["id"],1)
    for budget in (None,5000):
        with pytest.raises(commerce.CommerceError) as error:
            commerce.preview_order(uid,budget)
        assert error.value.code=="BUDGET_EXCEEDED"
    assert not commerce.list_orders(uid)

