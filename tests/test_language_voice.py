import pytest
from backend import i18n, stt

@pytest.mark.parametrize("text,lang",[("naku dosa kavali","rte"),("total entha","rte"),("నాకు దోసె","te"),("mujhe dosa chahiye","rhi"),("मुझे डोसा","hi"),("show me dosa","en")])
def test_style(text,lang):
    assert i18n.style(text)==lang

@pytest.mark.parametrize("lang",["rte","te","rhi","hi"])
def test_reply_keeps_numbers(lang):
    out=i18n.localise("Added 2 × Plain Dosa. Cart total ₹210.00.",lang)
    assert "Plain Dosa" in out and "₹210.00" in out and "Added" not in out

def test_stt_off_by_default():
    from fastapi.testclient import TestClient
    from backend.main import app
    c=TestClient(app)
    assert c.get("/api/stt/config").json()["mode"]=="browser"
    assert c.post("/api/stt",content=b"x").status_code==401

@pytest.mark.parametrize("lang",["rte","te","rhi","hi"])
@pytest.mark.parametrize("text",["Plain Dosa at Hub: ₹90, 20 min, rated 4.5","Order ORD-1 has been cancelled.","Cheapest of the ones shown: X","Your cart is already empty.","Which dish? Say first, second or third."])
def test_more_replies_localised(text,lang):
    assert i18n.localise(text,lang) != text
