import pytest
from tests.test_cancel import chat, place
from backend.reorder import usual
from backend.extra import meal_period

def test_live_stream_and_reopen(tmp_path, monkeypatch):
    from backend import commerce, db, main
    from fastapi.testclient import TestClient
    import json
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "stream.db")
    monkeypatch.setattr(commerce, "ORDER_STEP_SECONDS", 2)
    db.init_db()
    user=commerce.create_eval_user_and_token(city="Hyderabad", diet="veg", budget=1999)
    uid=user["user_id"]
    dish=commerce.search_dishes(uid,query="dosa")["dishes"][0]
    commerce.add_to_cart(uid,dish["id"],1)
    order=commerce.place_order(uid,commerce.preview_order(uid)["confirmation_id"])
    url="/api/orders/"+order["id"]+"/stream"
    client=TestClient(main.app)
    assert client.get(url).status_code==401
    headers={"Authorization":"Bearer "+user["token"]}
    response=client.get(url,headers=headers)
    statuses=[json.loads(line[5:])["status"] for line in response.text.splitlines() if line.startswith("data:")]
    assert statuses==["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED","DELIVERED"]
    assert "event: complete" in client.get(url,headers=headers).text

def test_clock():
    assert [meal_period(h) for h in (5,11,16,19,23,0)] == ["breakfast","lunch","snack","dinner","late night","late night"]

def test_meal(chat):
    assert "before fees" in chat("What should I eat now?")
    assert not chat.cart()

def test_memory(chat):
    place(chat)
    assert "Previous total" in chat("what did I order last time?")
    assert "no order yesterday" in chat("same as yesterday").lower()
    assert "stands out" in chat("order my usual")
    assert not chat.cart()
    place(chat)
    assert "usual meal" in chat("order my usual")
    assert chat.cart()==[1] and len(chat.orders())==2

def test_tie():
    a,b=[dict(items=[dict(dish_id=i,quantity=1)]) for i in range(2)]
    assert usual([a,b,a,b]) is None
    assert usual([b,a,a])==a

@pytest.mark.parametrize("no,yes",[("vaddu cancel cheyaku","avunu cancel chey"),("nahi rehne do","haan cancel karo"),("వద్దు","అవును రద్దు చేయి"),("नहीं","हाँ रद्द करो")])
def test_consent(chat,no,yes):
    place(chat)
    chat("cancel my order")
    assert "unchanged" in chat(no)
    chat("cancel order "+chat.orders()[0]["id"])
    chat(yes)
    assert chat.orders()[0]["status"]=="CANCELLED"
