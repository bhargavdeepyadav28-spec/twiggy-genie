"""Group ordering from chat, backed by the real group operations."""
import re
from . import commerce
from .db import db_session

PATTERNS = (
    ("join", r"join .*?\b(?=[a-z]*[A-Z0-9])([A-Za-z0-9]{8})$"),
    ("split", r"how much .*(?:each|per person)|split|okko?kkar(?:u|iki) entha|har ek .*kitna"),
    ("who", r"who (?:has )?added|evaru .*add|kisne .*add"),
    ("import", r"add (?:everyone|every one|all).*(?:cart)|andari .*cart|sabka .*cart"),
    ("checkout", r"(?:proceed|checkout).*group|group checkout"),
    ("remove", r"remove my (?:item|food|dish)"),
    ("set", r"change my quantity to (\d{1,2}|one|two|three|four|five)"),
    ("create", r"(?:create|start|make) (?:a )?group|group create|order with (?:my )?friends|friends (?:tho|ke saath) .*order"),
    ("show", r"group cart|group order chupinchu|group .*dikhao|invite .*friends"),
)

def parse(text):
    t = text.strip(" .!?")
    if re.fullmatch(r"track (?:our |my |the )?group order",t,re.I): return "tracking", None
    if re.search(r"\b(don't|dont|not|never|track|cancel)\b|vaddu|\bmat\b", t, re.I):
        return None
    for op, pattern in PATTERNS:
        m = re.search(pattern, t, re.I)
        if m:
            return op, m[1] if m.groups() else None
    return None

def _latest(user_id):
    with db_session() as conn:
        row = conn.execute("SELECT code FROM group_orders g WHERE host_user_id=? OR EXISTS (SELECT 1 FROM group_members i WHERE i.group_code=g.code AND i.removed=0 AND i.user_id=?) ORDER BY rowid DESC LIMIT 1", (user_id, user_id)).fetchone()
    return row[0] if row else None

def run(user_id, command, selection):
    """Return (reply, preview)."""
    op, arg = command
    try:
        if op == "create":
            cart = commerce.view_cart(user_id)
            rid = cart.get("restaurant_id") if cart.get("items") else next((d["restaurant_id"] for d in [selection.get("picked")] if d), None)
            if not rid:
                return "Which restaurant? Pick a dish or add one to your cart, then ask me to create the group.", None
            g = commerce.create_group_order(user_id, rid)
            selection["group"] = g["code"]
            return f"Group created for {g.get('restaurant_name', 'this restaurant')}. Code: {g['code']}. Share it with your friends.", None
        code = arg if op == "join" else selection.get("group") or _latest(user_id)
        if not code:
            return "You have no group order yet. Create one or send “join group CODE”.", None
        if op == "join":
            commerce.join_group(user_id, code)
        g = commerce.group_view(code,user_id)
        if g.get("invitation"):
            return "Join the group to see the shared cart.", None
        if op == "tracking":
            track=g.get("tracking")
            if not track:
                return "No confirmed order is linked to this group yet.", None
            return f"Group order {track['id']} · {track['status']} · {track['minutes']} min remaining.", None
        selection["group"] = g["code"]
        head = f"Group {g['code']} ({g['status']}) at {g['restaurant_name']}"
        mine = [i for i in g["items"] if i["user_id"] == user_id]
        if op in ("remove", "set"):
            if len(mine) != 1:
                return ("You have no item in this group." if not mine else "You have several items. Change them on the group page."), None
            qty = 0 if op == "remove" else int({"one":1,"two":2,"three":3,"four":4,"five":5}.get(arg.lower(), arg))
            commerce.set_group_item(user_id, g["code"], mine[0]["item_id"], qty)
            return (f"Removed your {mine[0]['dish_name']}." if not qty else f"Your {mine[0]['dish_name']} is now × {qty}."), None
        if op == "import":
            commerce.import_group_to_host_cart(user_id, g["code"])
            return "Everyone's items are now in your cart. Say “proceed with group checkout” to review.", None
        if op == "checkout":
            if g["host_user_id"] != user_id or g["status"] == "OPEN":
                return "The host first needs to add everyone's food to the cart.", None
            p = commerce.preview_order(user_id)
            return f"Review ₹{p['total_amount']:.2f}, then say “confirm my order”.", p
        by, names = {}, {}
        for i in g["items"]:
            key = i.get("user_id") or i["participant_name"]
            names[key] = i["participant_name"]
            by[key] = by.get(key, 0) + i["line_total"]
        if not by:
            return f"{head}. Nobody has added food yet. Code: {g['code']}.", None
        people = "; ".join(f"{names[k]}: ₹{v:.2f}" for k, v in by.items())
        extra = f" Equal split with fees: ₹{g['total_amount'] / len(by):.2f} each." if op == "split" else ""
        return f"{head}. Items by person: {people}. Total with fees ₹{g['total_amount']:.2f}.{extra}", None
    except commerce.CommerceError as exc:
        return str(getattr(exc, "message", exc)), None
