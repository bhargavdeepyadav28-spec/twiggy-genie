"""Repeat the last order into an empty cart. It previews and never places."""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
MEMORY = re.compile(r"(order my usual|my usual|what do i usually order|show my favou?rite dishes|what did i order last time|show my last meal|naa usual order chey|mera usual order karo)[.!?]*", re.I)

def usual(past):
    def basket(o):
        return tuple(sorted((i["dish_id"], i["quantity"]) for i in o["items"]))
    counts = Counter(map(basket, past)).most_common()
    if not counts or counts[0][1] < 2 or (len(counts)>1 and counts[0][1]==counts[1][1]):
        return None
    return next(o for o in past if basket(o)==counts[0][0])
from . import commerce, i18n

PATTERN = re.compile(r"\bre-?order\b|\brepeat (?:my )?(?:last|previous|yesterday'?s?) (?:order|meal)\b|\bsame (?:order )?as (?:last time|before|yesterday)\b|\b(?:yesterday|last|ninna|previous)\b.*\border\b.*\b(?:again|malli)\b|\b(?:pichla|last|kal)\b.*\border\b.*\b(?:dobara|phir se)\b|పాత ఆర్డర్ మళ్ళీ|पिछला ऑर्डर (?:फिर|दोबारा)", re.I)

def matches(text):
    if MEMORY.fullmatch(text.strip()):
        return True
    return bool(PATTERN.search(text)) and not re.search(r"\b(don'?t|not|never|cancel|track|mat)\b|vaddu|nahi", text, re.I)

SAY = {
 "none": ("You have no previous order to repeat.", "Malli order cheyadaniki paatha order ledu.", "మళ్ళీ చేయడానికి పాత ఆర్డర్ లేదు.", "Dohrane ke liye koi pichla order nahi hai.", "दोहराने के लिए कोई पिछला ऑर्डर नहीं है।"),
 "busy": ("Your cart already has items, so I left it unchanged. Clear it first to reorder.", "Cart lo already items unnayi, anduke marchaledu. Reorder ki mundu clear cheyyandi.", "కార్ట్‌లో ఇప్పటికే వస్తువులు ఉన్నాయి, అందుకే మార్చలేదు. ముందు ఖాళీ చేయండి.", "Cart mein pehle se items hain, isliye kuch nahi badla. Pehle cart khaali karein.", "कार्ट में पहले से आइटम हैं, इसलिए कुछ नहीं बदला। पहले कार्ट खाली करें।"),
 "gone": ("That order cannot be repeated right now: {x} Your cart is still empty.", "Aa order ippudu malli cheyalemu: {x} Cart khaaligane undi.", "ఆ ఆర్డర్ ఇప్పుడు మళ్ళీ చేయలేము: {x} కార్ట్ ఖాళీగానే ఉంది.", "Wo order abhi dobara nahi ho sakta: {x} Cart khaali hai.", "वह ऑर्डर अभी दोबारा नहीं हो सकता: {x} कार्ट खाली है।"),
 "ok": ("I added your last order. Review {x}, then say “confirm my order”.", "Mee last order cart lo add chesanu. {x} check chesi “confirm my order” anandi.", "మీ చివరి ఆర్డర్ కార్ట్‌లో చేర్చాను. {x} సరిచూసి “confirm my order” అనండి.", "Aapka last order cart mein daal diya. {x} check karke “confirm my order” kahiye.", "आपका पिछला ऑर्डर कार्ट में डाल दिया। {x} जाँचकर “confirm my order” कहें।"),
}

def run(user_id, message, selection):
    lang = i18n.style(message)
    def done(key, x="", preview=None):
        text = SAY[key][("en", "rte", "te", "rhi", "hi").index(lang)].format(x=x)
        return {"type": "final", "reply": text, "preview": preview, "tool_events": [], "selection": selection}
    past = [o for o in commerce.list_orders(user_id) if str(o.get("status", "")).upper() != "CANCELLED"]
    if not past:
        return done("none")
    query = message.strip().lower().rstrip(".!?")
    def answer(reply):
        return {"type":"final","reply":reply,"tool_events":[],"selection":selection}
    if re.search(r"\bsame (?:order )?as yesterday\b", query):
        date = datetime.now(IST).date()-timedelta(days=1)
        past = [o for o in past if datetime.fromtimestamp(o["placed_at"],IST).date()==date]
        if not past:
            return answer("I found no order yesterday. Try ‘show my last meal’ instead.")
        if len(past)>1:
            return answer("You ordered more than once yesterday. Please choose a meal from Orders.")
    if "favorite" in query or "favourite" in query:
        names=Counter(i.get("dish_name") or i.get("name") for o in past for i in o["items"])
        return answer("Most frequently ordered: "+", ".join(f"{name} ({n})" for name,n in names.most_common(3)))
    if "usual" in query:
        choice=usual(past)
        if not choice:
            return answer("No single meal stands out yet. Try ‘show my last meal’.")
        past=[choice]
    if query in ("my usual","what do i usually order","what did i order last time","show my last meal"):
        items=", ".join(f"{i['quantity']} × {i.get('dish_name') or i.get('name')}" for i in past[0]["items"])
        return answer(f"{past[0]['restaurant_name']}: {items}. Previous total ₹{past[0]['total_amount']:.2f}.")
    if commerce.view_cart(user_id).get("items"):
        return done("busy")
    try:
        for item in past[0]["items"]:
            commerce.add_to_cart(user_id, item["dish_id"], item["quantity"])
        preview = commerce.preview_order(user_id)
        if query.endswith("yesterday"):
            result=answer(f"Yesterday's meal is in the cart. Review ₹{preview['total_amount']:.2f} before confirming.")
            result["preview"]=preview
            return result
        if "usual" in query:
            result=answer(f"Your usual meal is in the cart. Review ₹{preview['total_amount']:.2f} before confirming.")
            result["preview"]=preview
            return result
    except commerce.CommerceError as exc:
        commerce.clear_cart(user_id)
        return done("gone", str(getattr(exc, "message", exc)))
    return done("ok", f"₹{preview['total_amount']:.2f}", preview)
