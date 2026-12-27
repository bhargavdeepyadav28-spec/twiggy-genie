"""Gemini here is MOCKED; no live model is called."""
import asyncio
from types import SimpleNamespace as N
from google import genai
from google.genai import types
from backend import db, genie_agent as ga

def test_routing_and_journey(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    from fastapi.testclient import TestClient
    from backend.main import app
    r = TestClient(app).post("/api/auth/register", json={"name":"Test","email":"a@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()
    uid = (r.get("user") or r)["id"]
    dish = ga.commerce.search_dishes(uid, query="biryani")["dishes"][0]
    calls = []
    class Fake:
        def __init__(self, **kw): self.models = self
        def generate_content(self, **kw):
            calls.append(1)
            part = (types.Part.from_function_call(name="search_dishes", args={"query":"biryani"}) if len(calls) % 2
                    else types.Part.from_text(text=f"{dish['name']} from {dish['restaurant_name']}"))
            return N(candidates=[N(content=types.Content(role="model", parts=[part]))], usage_metadata=None)
    monkeypatch.setattr(genai, "Client", Fake)
    monkeypatch.setattr(ga, "get_active_gemini_key", lambda: "fake")
    sid = None
    def talk(msg):
        nonlocal sid
        async def go(): return [e async for e in ga.run_genie_turn(uid, msg, session_id=sid)]
        done = asyncio.run(go())[-1]; sid = done["session_id"]; return done
    for msg in ["Naku spicy biryani kavali", "मुझे बिरयानी चाहिए"]:
        assert talk(msg)["metadata"]["llm_provider"] == "gemini"
    n = len(calls)
    assert "Added" in talk("add the first one")["reply"]
    assert talk("place my order")["preview"]
    assert talk("confirm my order")["order"]["id"]
    assert talk("track my order") and len(calls) <= n + 2
