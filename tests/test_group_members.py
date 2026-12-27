from backend import db, commerce

def test_membership_and_import_safety(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    from fastapi.testclient import TestClient
    from backend.main import app
    c = TestClient(app)
    def user(n, **extra):
        r = c.post("/api/auth/register", json={"name":"User"+n,"email":n+"@example.com","password":"Passw0rd!23","city":"Hyderabad",**extra}).json()
        return r["user"]["id"], {"Authorization":"Bearer "+r["token"]}
    (a,ha),(b,hb),(d,hd) = user("a"), user("b"), user("d", allergens=["dairy"])
    dishes = commerce.search_dishes(a, limit=50)["dishes"]
    milk = next(x for x in dishes if "dairy" in x["allergens"])
    g = c.post("/api/groups", headers=ha, json={"restaurant_id":milk["restaurant_id"]}).json()["code"]
    url = f"/api/groups/{g}"
    add = lambda h: c.post(url+"/items", headers=h, json={"participant_name":"x","dish_id":milk["id"],"quantity":1})
    assert len(c.post(url+"/join", headers=hb).json()["members"]) == 2
    assert add(hd).status_code >= 400
    assert c.delete(f"{url}/members/{a}", headers=hb).status_code == 403
    add(hb)
    assert c.delete(f"{url}/members/{b}", headers=hb).json()["items"] == []
    assert c.post(url+"/join", headers=hb).status_code == 200
    assert c.delete(f"{url}/members/{b}", headers=ha).status_code == 200
    assert add(hb).status_code == 403
    assert c.post(url+"/status?open=false", headers=hb).status_code == 403
    c.post(url+"/status?open=false", headers=ha); assert add(ha).status_code == 409
    c.post(url+"/status?open=true", headers=ha); assert add(ha).status_code < 300
    other = next(x for x in dishes if x["restaurant_id"] != milk["restaurant_id"])
    commerce.add_to_cart(a, other["id"], 1)
    assert c.post(url+"/import", headers=ha).status_code == 409
    assert commerce.view_cart(a)["items"][0]["dish_id"] == other["id"]
    commerce.clear_cart(a)
    assert c.post(url+"/import", headers=ha).status_code == 200
    assert c.post(url+"/import", headers=ha).status_code == 409
    assert commerce.view_cart(a)["items"][0]["quantity"] == 1
    anonymous = c.post(url+"/items", json={"participant_name":"x","dish_id":milk["id"],"quantity":1})
    assert anonymous.status_code == 401
