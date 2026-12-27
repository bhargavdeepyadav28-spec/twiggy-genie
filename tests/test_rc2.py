import pytest
from backend import talk, i18n, db, stt

@pytest.mark.parametrize("ordinal,index",[(v,i) for i,values in enumerate([
    ["modati","pehla","మొదటి","पहले"],["rendo","dusre","రెండో","दूसरे"],["moodo","teesre","మూడో","तीसरे"]]) for v in values])
@pytest.mark.parametrize("price",["price","cost"])
def test_reference(ordinal,index,price):
    assert talk.parse(f"{ordinal} {price}?")==("price",index)

@pytest.mark.parametrize("text,op",[("మొత్తం ఎంత","total"),("कुल कितना","total"),("రెండో ధర ఎంత","price"),("दूसरे की कीमत","price"),("sabse tez","rank"),("తక్కువ ధర","rank")])
def test_native(text,op):
    assert talk.parse(text)[0]==op

def test_whisper_payload(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from backend.main import app
    monkeypatch.setattr(db,"DB_PATH",tmp_path/"voice.db")
    db.init_db()
    c=TestClient(app)
    token=c.post("/api/eval/token",json={"city":"Hyderabad"}).json()["token"]
    h={"Authorization":"Bearer "+token,"Content-Type":"audio/webm"}
    monkeypatch.setattr(stt,"MODE","whisper")
    monkeypatch.setattr(stt,"transcribe",lambda b,l:f"{l} {len(b)}")
    assert c.post("/api/stt?language=te",content=b"a"*150000,headers=h).json()=={"text":"te 150000"}
    assert c.post("/api/stt",content=b"",headers=h).status_code==422
    assert c.post("/api/stt?language=xx",content=b"x",headers=h).status_code==422
    assert c.post("/api/stt",content=b"a"*10000001,headers=h).status_code==413
