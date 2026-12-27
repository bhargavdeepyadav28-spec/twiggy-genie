"""Run only against the local simulator, using fresh users and the official SDK."""
import asyncio
from contextlib import asynccontextmanager
import httpx
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE="http://127.0.0.1:18672"
REQUIRED=set("search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split())

@asynccontextmanager
async def client(budget):
    async with httpx.AsyncClient(trust_env=False,timeout=20) as api:
        response=await api.post(BASE+"/api/eval/token",json={
            "diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":budget})
        response.raise_for_status()
        token=response.json()["token"]
    async with httpx2.AsyncClient(headers={"Authorization":"Bearer "+token},trust_env=False) as transport:
        async with streamable_http_client(BASE+"/mcp",http_client=transport) as streams:
            async with ClientSession(*streams[:2]) as session:
                await session.initialize()
                yield session

async def call(session,name,**params):
    result=await session.call_tool(name,params)
    content=getattr(result,"structured_content",None) or getattr(result,"structuredContent",None)
    assert isinstance(content,dict),name
    return content

async def main():
    async with client(9000) as a, client(1) as b:
        tools=(await a.list_tools()).tools
        assert REQUIRED <= {t.name for t in tools} and len(tools)==14
        for tool in tools:
            schema=getattr(tool,"output_schema",None) or getattr(tool,"outputSchema",None)
            assert schema and schema.get("properties") and schema.get("anyOf"),tool.name
        print("14 schemas discovered including all eight required tools")
        result=await call(a,"search_dishes",max_eta=30,max_price=300,min_spice=1)
        dish=result["dishes"][0]
        assert dish["veg_type"]=="veg" and "peanut" not in dish["allergens"]
        assert dish["eta_minutes"]<=30 and dish["price"]<=300
        await call(a,"add_to_cart",dish_id=dish["id"])
        assert not (await call(b,"view_cart"))["items"]
        await call(b,"add_to_cart",dish_id=dish["id"])
        for params in ({},{"max_budget":9000}):
            assert (await call(b,"preview_order",**params))["error_code"]=="BUDGET_EXCEEDED"
        print("Two accounts isolated and saved cap preserved with omitted or higher request cap")
        preview=await call(a,"preview_order")
        key=preview["confirmation_id"]
        assert (await call(b,"place_order",confirmation_id=key))["ok"] is False
        await call(a,"update_cart_item",dish_id=dish["id"],quantity=2)
        assert (await call(a,"place_order",confirmation_id=key))["ok"] is False
        preview=await call(a,"preview_order")
        key=preview["confirmation_id"]
        order=await call(a,"place_order",confirmation_id=key)
        assert order["status"]=="PLACED"
        assert (await call(a,"place_order",confirmation_id=key))["ok"] is False
        assert (await call(a,"track_order",order_id=order["id"]))["id"]==order["id"]
        assert (await call(a,"cancel_order",order_id=order["id"]))["status"]=="CANCELLED"
        print("Foreign, stale and repeated confirmations rejected, fresh confirmation, tracking and cancellation passed")

if __name__=="__main__":
    asyncio.run(main())
