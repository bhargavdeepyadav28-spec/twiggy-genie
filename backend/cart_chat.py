"""Cart edits from chat. The backend cart is the source of truth."""
import re
from .dialogue import NUM

N = r"(\d{1,2}|" + "|".join(NUM) + ")"

def parse(text):
    t = text.lower().replace("’", "'").strip(" .!")
    for op, pattern in (
        ("set", rf"(?:make (?:it|that)|change (?:the )?quantity to|set (?:it )?to|i only (?:need|want)) {N}"),
        ("inc", rf"add {N} more"), ("dec", rf"remove {N}"),
        ("double", r"double it"),
        ("delete", r"(?:remove|delete) (?:it|this|that|(?:the )?last item|the item)|i don't want (?:this|it)"),
        ("cheaper", r"(?:replace|swap) (?:it|this) with (?:the |a )?cheaper(?: one| option)?"),
    ):
        m = re.fullmatch(pattern, t)
        if m:
            return op, int(NUM.get(m[1], m[1])) if m.groups() else 1
    return other(t)

# Telugu, romanized Telugu, Hindi and Hinglish forms of the same intents.
W = {"okati":1,"oka":1,"ek":1,"rendu":2,"do":2,"moodu":3,"teen":3,"naalugu":4,"char":4,"ఒకటి":1,"రెండు":2,"एक":1,"दो":2,"तीन":3}
Q = "(" + "|".join(W) + r"|\d{1,2})"
CHEAP = r"(?:thakkuva|takkuva|sasta|saste|తక్కువ|सस्ता)"
PATTERNS = (
    ("inc", rf"(?:inkokati|inko ?okati|ఇంకొకటి|ek aur|aur ek|एक और)(?: add)?(?: chey+i?| karo| kar do| daalo| చేయి| करो)?"),
    ("dec", rf"{Q} (?:remove chey+i?|teesey+i?|hata do|hatao|kam karo|తీసేయి|हटा दो|कम करो)"),
    ("set", rf"(?:quantity )?{Q} (?:chey+i?|kar do|karo|kardo|చేయి|कर दो)"),
    ("delete", r"(?:idhi|idi|adi|ఇది) (?:vaddu|వద్దు|teesey+i?)|(?:isko|ise|yeh|इसे) (?:hata do|hatao|nahi chahiye|हटा दो)"),
    ("cheaper", rf".*{CHEAP}.*"),
    ("show", r"(?:na |mera |my )?(?:cart (?:lo |mein |me )?(?:em(?:i)? ?unnayi|kya hai|chupinchu|dikhao)|కార్ట్.*(?:ఏమి|చూపించు).*|कार्ट.*(?:क्या|दिखाओ).*)"),
    ("swap", r"(?:yes,? replace(?: it)?|confirm replacement|haan badal do|avunu marchu)"),
)

def other(text):
    for op, pattern in PATTERNS:
        m = re.fullmatch(pattern, text)
        if m:
            g = m.groups()[0] if m.groups() else None
            return op, int(W.get(g, g)) if g else 1
    return None

def core(name):
    return name.split(" (")[0].lower()

async def run(call, command, selection):
    """Return a reply, or None when the command is not about the current cart."""
    op, n = command
    cart = await call("view_cart", {})
    items = cart.get("items") or []
    if op == "show":
        return ", ".join(f"{i['quantity']} × {i['name']}" for i in items) + f". Total ₹{cart['total_amount']:.2f}." if items else "Your cart is empty."
    if op == "swap":
        swap = selection.pop("swap", None)
        if not swap or not any(i["dish_id"] == swap[0] for i in items):
            return "There is no replacement waiting. Your cart is unchanged."
        result = await call("replace_cart_item", {"old_dish_id": swap[0], "new_dish_id": swap[1]})
        return f"Replaced. Cart total ₹{result['total_amount']:.2f}." if result.get("ok") else result.get("message", "Replacement failed. Your cart is unchanged.")
    picked = (selection.get("picked") or {}).get("id")
    if not items or (picked and op in ("set", "double") and not any(i["dish_id"] == picked for i in items)):
        return None
    match = [i for i in items if i["dish_id"] == picked] or (items if len(items) == 1 else [])
    if not match:
        return "Which dish: " + ", ".join(i["name"] for i in items) + "? Nothing changed."
    item = match[0]
    if op == "cheaper":
        menu = await call("get_menu", {"restaurant_id": item["restaurant_id"]})
        price = item["line_total"] / item["quantity"]
        options = sorted((d for d in menu.get("dishes", []) if core(d["name"]) == core(item["name"]) and d["price"] < price), key=lambda d: d["price"])
        if not options:
            return f"I found no cheaper version of {item['name']} on this menu. Your cart is unchanged."
        new = options[0]
        if new["name"].partition(" (")[2] != item["name"].partition(" (")[2]:
            selection["swap"] = [item["dish_id"], new["id"]]
            return f"Current: {item['name']} ₹{price:.2f}. Cheaper: {new['name']} ₹{new['price']:.2f}, saving ₹{(price - new['price']) * item['quantity']:.2f} before fees. The portion may differ and sizes aren't listed. Say “yes replace it” to swap."
        result = await call("replace_cart_item", {"old_dish_id": item["dish_id"], "new_dish_id": new["id"]})
        if not result.get("ok"):
            return result.get("message", "Replacement failed. Your cart is unchanged.")
        saved = (price - new["price"]) * item["quantity"]
        return f"Replaced {item['name']} with {new['name']}, saving ₹{saved:.2f} before fees. Cart total ₹{result['total_amount']:.2f}."
    now = item["quantity"]
    qty = {"set": n, "inc": now + n, "dec": max(0, now - n), "double": now * 2, "delete": 0}[op]
    result = await call("update_cart_item", {"dish_id": item["dish_id"], "quantity": qty})
    if not result.get("ok"):
        return result.get("message", "Unable to update the cart.")
    what = f"{item['name']} is now × {qty}" if qty else f"Removed {item['name']}"
    return f"{what}. Cart total ₹{result.get('total_amount', 0):.2f}."
