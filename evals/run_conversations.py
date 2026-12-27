"""Offline conversation scenarios, separate from the competition evaluator."""
import asyncio, json, os, re, tempfile, pathlib
from backend import db, genie_agent as ga
def run():
    db.DB_PATH = pathlib.Path(tempfile.mkdtemp()) / "c.db"; db.init_db()
    ga.get_active_gemini_key = lambda: ""
    from fastapi.testclient import TestClient
    from backend.main import app
    uid = TestClient(app).post("/api/auth/register", json={"name":"Eval","email":"eval@example.com","password":"Passw0rd!23","city":"Hyderabad"}).json()["user"]["id"]
    failed, total = [], 0
    for line in [line for name in ("conversations.txt", "context94.txt") for line in pathlib.Path(__file__).with_name(name).read_text(encoding="utf-8-sig").splitlines()]:
        if not line or line.startswith("#"): continue
        total += 1
        turns, check = line.split(" => ")
        ga.commerce.clear_cart(uid); before = len(ga.commerce.list_orders(uid)); sid = None
        try:
            for msg in turns.split(" / "):
                msg = "show me dosa" if msg == "d" else msg
                async def go(): return [e async for e in ga.run_genie_turn(uid, msg, session_id=sid)]
                events = asyncio.run(go()); last = events[-1]; sid = last.get("session_id", sid)
            reply = last.get("reply", ""); kind, _, arg = check.partition(" ")
            items = ga.commerce.view_cart(uid)["items"]; new = len(ga.commerce.list_orders(uid)) - before
            generic = reply.startswith("What would you like to eat")
            ok = {"C": lambda: bool((last.get("selection") or last.get("metadata", {}).get("selection") or {}).get("choices")),
                  "T": lambda: bool(re.search(arg, reply, re.I)) and not generic,
                  "G": lambda: not generic and new == 0,
                  "Q": lambda: [i["quantity"] for i in items] == json.loads(arg) and new == 0,
                  "B": lambda: ga.commerce.view_cart(uid).get("total_amount", 0) <= int(arg) and new == 0 and not generic,
                  "P": lambda: bool(last.get("preview")) and new == 0,
                  "N": lambda: new == 0, "O": lambda: new == 1}[kind]()
        except Exception as exc:
            ok, reply = False, repr(exc)
        if not ok: failed.append((turns, check, reply[:70].replace("\n", " ")))
    return total, failed
if __name__ == "__main__":
    total, failed = run()
    for f in failed: print("FAIL", " | ".join(f))
    print(f"{total - len(failed)}/{total} scenarios passed (offline)")

