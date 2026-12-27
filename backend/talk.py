"""Questions about dishes already shown, and Telugu/Hindi follow-up phrasing."""
import re
from . import commerce
from .db import db_session

def canonical(text):
    t = text.lower().strip(" .!?")
    for pattern, english in (
        (r"(?:rendu|do) (?:kavali|chahiye)", "i want two"),
        (r"(?:moodu|teen) (?:kavali|chahiye)", "i want three"),
        (r"(?:cart lo (?:pettu|add chey+i?)|cart (?:mein|me) (?:daalo|dalo|add karo))", "add it to my cart"),
        (r"(?:first|modati|pehla) (?:dhi|di|wala)(?: (?:kavali|chahiye))?", "add the first one"),
        (r"(?:second|rendo|dusra) (?:dhi|di|wala)(?: (?:kavali|chahiye))?", "add the second one"),
    ):
        if re.fullmatch(pattern, t):
            return english
    return text

PRICE = r"(?:price|cost|how much|entha|enta|kitna|kitne)"

def parse(text):
    t = text.lower().strip(" .!?")
    # Keep these read-only. A reference must resolve against this session.
    if re.match(r"^(?:don['’]?t|do not|never|please don['’]?t|please do not)\s+(?:add|place|order|confirm|remove|cancel|buy|change|clear|delete|reorder|checkout|submit)\b",t):
        return "hold", None
    if re.fullmatch(r"(?:compare (?:these|them|the options|prices|all three)|what(?:'s| is) the difference(?: between (?:these|them))?|veetilo theda enti|inme kya farak hai)",t):
        return "compare", None
    if not re.search(r"\b(add|order|confirm|remove|replace|buy|cancel)\b", t):
        ref = re.search(r"\b(first|second|third|modati|rendo|moodo|pehla|dusra|teesra|1st|2nd|3rd)\b",t)
        if ref:
            idx="first second third modati rendo moodo pehla dusra teesra 1st 2nd 3rd".split().index(ref[1]) % 3
            for field,pat in (("restaurant",r"\b(restaurant|kitchen|hotel|ekkada|kahaan)\b"),("rating",r"\b(rating|rated|stars)\b"),("eta",r"\b(eta|minutes|time|how long|delivery time|eppudu|kab)\b")):
                if re.search(pat,t): return "detail",(idx,field)
        budget = re.fullmatch(r"(?:which (?:of these|ones)|anything here|options here)(?: are| is)? (under|below|up to|within) (?:rs\.? ?|₹)?(\d{1,5})",t)
        if budget: return "filter",(int(budget[2]),budget[1] in ("within","up to"))
    # Match a reference to a previous result, never an instruction to buy.
    if not re.search(r"\b(add|order|remove|cancel|replace)\b", t):
        ordinals = ("first|modati|pehla|pehle|మొదటి|पहला|पहले", "second|rendo|rendava|dusra|dusre|రెండో|రెండవ|दूसरा|दूसरे", "third|moodo|teesra|teesre|మూడో|तीसरा|तीसरे")
        if re.search(r"\b(price|cost|entha|enta|kitna|kitne|daam)\b|ధర|ఎంత|कीमत|कितन",t):
            for i, pattern in enumerate(ordinals):
                if re.search(r"(?:^|\s)(?:"+pattern+r")(?=\s|$)", t):
                    return "price", i
        if re.fullmatch(r"(?:sabse sasta|sasta wala|thakkuva dhara|తక్కువ ధర|सबसे सस्ता)(?: kaunsa| edi| hai)?", t):
            return "rank","cheapest"
        if re.fullmatch(r"(?:sabse tez|twaraga vacchedi|త్వరగా వచ్చేది|सबसे तेज़)(?: kaunsa| edi| hai)?", t):
            return "rank","fastest"
        if re.fullmatch(r"(?:మొత్తం ఎంత|कुल कितना|మొత్తం|टोटल कितना|mottham entha|kul kitna)",t):
            return "total",None
    if re.search(r"(?:total (?:entha|enta|kitna)|(?:my )?(?:final )?total(?: amount)?$|cost including delivery|kitna hua)", t):
        return "total", None
    m = re.search(r"\b(?:which|what) (?:cities|city) (?:have|has|sells?) ([a-z ]+)$", t)
    if m:
        return "cities", m[1]
    m = re.search(r"\b(first|second|third)\b", t)
    if m and re.search(PRICE, t):
        return "price", ("first", "second", "third").index(m[1])
    if re.fullmatch(r"(?:which (?:one |restaurant )?(?:is |delivers )?(?:the )?|what is the )(cheapest|fastest|better|best)(?: option| one| of these)?", t):
        return "rank", t
    if re.fullmatch(r"why (?:did you )?(?:recommend|suggest)(?:ed)? (?:this|these|it|that)", t):
        return "why", None
    if re.fullmatch(r"(?:show (?:me )?)?(?:something else|other options|alternatives|inka em(?:aina)? unnayi|aur (?:kuch )?dikhao)", t):
        return "else", None
    return None

def line(d):
    return f"{d['name']} at {d['restaurant_name']}: ₹{d['price']:g}, {d['eta_minutes']} min, rated {d['rating']}"

def run(user_id, command, selection):
    """Return a grounded reply, or None to let the normal router handle it."""
    op, arg = command
    choices = selection.get("choices") or []
    if op == "hold":
        return "No changes made. Your cart and orders are unchanged."
    if op in ("compare","detail","filter") and not choices:
        return "Which dishes should I show first?"
    if op == "detail":
        idx,field=arg
        if idx>=len(choices): return "I have not shown that many dishes."
        d=choices[idx]
        selection["picked"]=d
        detail={"restaurant":f"Restaurant: {d['restaurant_name']}", "rating":f"Rating: {d['rating']}", "eta":f"Estimated delivery: {d['eta_minutes']} min"}[field]
        return f"{d['name']} — {detail}."
    if op == "compare":
        return "Price, delivery and rating: " + "; ".join(line(d) for d in choices[:3])
    if op == "filter":
        cap,inclusive=arg
        options=[d for d in choices if d["price"] < cap or (inclusive and d["price"]==cap)]
        if not options: return "None of these dishes fit that price. Try a wider search."
        selection.pop("picked",None)
        selection["choices"]=options
        return "Before fees: " + "; ".join(line(d) for d in options)
    if op == "total":
        cart = commerce.view_cart(user_id)
        if not cart.get("items"):
            return "Your cart is empty, so there is no total yet."
        return f"Items ₹{cart['subtotal']:.2f}, delivery ₹{cart['delivery_fee']:.2f}, GST ₹{cart['tax']:.2f}. Total ₹{cart['total_amount']:.2f}."
    if op == "cities":
        with db_session() as conn:
            rows = conn.execute("SELECT DISTINCT r.city FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE r.is_open=1 AND instr(lower(d.name), ?) > 0 ORDER BY 1", (arg.strip(),)).fetchall()
        return f"Open kitchens list {arg} in: " + ", ".join(r[0] for r in rows) + "." if rows else f"I found no open kitchen listing {arg} in this catalogue."
    if not choices:
        return None
    if op == "price":
        if arg >= len(choices):
            return "I have not shown that many dishes."
        selection["picked"] = choices[arg]
        return line(choices[arg]) + ". This price excludes delivery and GST."
    if op == "rank":
        key, label = (("price", "Cheapest") if "cheapest" in arg else ("eta_minutes", "Fastest") if "fastest" in arg else ("rating", "Highest rated"))
        best = (max if key == "rating" else min)(choices, key=lambda d: d[key])
        selection["picked"] = best
        return f"{label} of the ones shown: {line(best)}."
    if op == "why":
        return "They matched your last search and your saved diet and allergy settings. " + "; ".join(line(d) for d in choices[:3]) + "."
    seen = {d["id"] for d in choices}
    found = commerce.search_dishes(user_id, query=choices[0]["category"], limit=20).get("dishes", [])
    fresh = [d for d in found if d["id"] not in seen][:3]
    if not fresh:
        return "I have no other matching options here."
    selection.pop("picked", None)
    selection["choices"] = fresh
    return "Other options: " + "; ".join(line(d) for d in fresh) + "."
