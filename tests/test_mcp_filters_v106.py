"""Exercise the MCP dispatcher, with isolated profiles and actual catalogue rows."""
import asyncio
import pytest
from backend import commerce, db, mcp_server

@pytest.fixture(scope="module")
def catalogue(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db, "DB_PATH", tmp_path_factory.mktemp("filters") / "local.db")
        db.init_db()
        yield

@pytest.mark.parametrize("diet,allergens,filters", [
    ("veg",["peanuts"],{"max_price":300,"max_eta":30}),
    ("jain",[],{"max_price":400}),
    ("eggetarian",[],{"max_spice":2}),
    ("nonveg",["milk","peanut"],{"min_spice":2}),
    ("veg",[],{"min_rating":4.0}),
    ("veg",[],{"max_price":150}),
    ("veg",[],{"max_eta":25}),
    ("veg",[],{"min_spice":2,"max_spice":3}),
    ("nonveg",[],{"diet":"veg"}),
    ("veg",[],{"diet":"nonveg"}),
    ("veg",[],{"diet":"jain"}),
    ("veg",["peanut"],{"exclude_allergens":["milk"]}),
    ("nonveg",[],{"sort_by":"eta"}),
    ("veg",[],{"sort_by":"price_asc"}),
    ("veg",[],{"max_price":1}),
])
def test_filters(catalogue,diet,allergens,filters):
    uid=commerce.create_eval_user_and_token(city="Hyderabad",diet=diet,allergens=allergens)["user_id"]
    result=asyncio.run(mcp_server.invoke_mcp_tool_for_user(uid,"search_dishes",filters))
    rows=result["dishes"]
    assert bool(rows)==(filters.get("max_price")!=1)
    forbidden={a.rstrip("s") for a in allergens+filters.get("exclude_allergens",[])}
    for d in rows:
        assert d["restaurant_is_open"] and d["restaurant_city"]=="Hyderabad"
        assert d["price"]<=filters.get("max_price",float("inf"))
        assert d["eta_minutes"]==d["prep_minutes"]+d["travel_minutes"]<=filters.get("max_eta",999)
        assert d["rating"]>=filters.get("min_rating",0)
        assert filters.get("min_spice",0)<=d["spice_level"]<=filters.get("max_spice",5)
        assert not forbidden.intersection(a.lower().rstrip("s") for a in d["allergens"])
        diets={diet,filters.get("diet")}
        if "jain" in diets:
            assert d["jain_friendly"]
        if diets.intersection({"veg","jain"}):
            assert d["veg_type"].lower()=="veg"
        if diet=="eggetarian":
            assert d["veg_type"].lower() in ("veg","egg","eggetarian")
    key={"eta":"eta_minutes","price_asc":"price"}.get(filters.get("sort_by"))
    if key:
        values=[d[key] for d in rows]
        assert values==sorted(values)
    assert not commerce.view_cart(uid)["items"]
