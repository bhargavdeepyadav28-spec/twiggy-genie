import asyncio
from backend import db, mcp_server as m

def test_all_14_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db"); db.init_db()
    from fastapi.testclient import TestClient
    from backend.main import app
    uid = TestClient(app).post("/api/auth/register", json={"name":"Test","email":"m@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()["user"]["id"]
    used = set()
    def call(tool, **args):
        used.add(tool)
        r = asyncio.run(m.invoke_mcp_tool_for_user(uid, tool, args))
        assert r.get("ok", True), (tool, r)
        return r
    names = [t["name"] for t in asyncio.run(m.list_mcp_tools_metadata())]
    assert len(names) == 14
    call("get_my_profile"); call("search_restaurants")
    a, b = call("search_dishes", query="dosa")["dishes"][0], None
    menu = call("get_menu", restaurant_id=a["restaurant_id"])["dishes"]
    b = next(d for d in menu if d["id"] != a["id"])
    call("add_to_cart", dish_id=a["id"], quantity=1); call("view_cart")
    call("update_cart_item", dish_id=a["id"], quantity=2)
    call("replace_cart_item", old_dish_id=a["id"], new_dish_id=b["id"])
    call("remove_from_cart", dish_id=b["id"]); call("add_to_cart", dish_id=a["id"]); call("clear_cart"); call("add_to_cart", dish_id=a["id"])
    p = call("preview_order")
    order = call("place_order", confirmation_id=p["confirmation_id"])
    oid = order.get("id") or order["order"]["id"]
    call("track_order", order_id=oid); call("cancel_order", order_id=oid)
    assert used == set(names)
