"""Fee explanations, spending caps and off-topic questions (offline mode)."""
import re
from datetime import datetime, timezone, timedelta

def meal_period(hour):
    if 5 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "snack"
    return "dinner" if 19 <= hour < 23 else "late night"

NOW = re.compile(r"(?:what should i eat now|suggest food now|ippudu em tinali|ab kya khaun)[?.!]*", re.I)
MEALS = {
    "breakfast": ("idli","dosa","poha"),
    "lunch": ("thali","rice","biryani"),
    "snack": ("samosa","sandwich","chaat"),
    "dinner": ("biryani","roti","dosa"),
    "late night": ("wrap","sandwich","dosa"),
}
from . import commerce, i18n

CAP = re.compile(r"(rendu|two|2|moodu|three|3) (?:kavali|chahiye).*?total (\d{2,5}) (?:datakudadhu|datakudadu|se zyada nahi)", re.I)
FEES = re.compile(r"\bgst\b|delivery (?:charges?|fee).*(?:why|enduku|kyun|so high|ekkuva|zyada)|(?:why|enduku|kyun).*delivery (?:charges?|fee)", re.I)
OFF = re.compile(r"\b(weather|joke|cricket|news|movie|song)\b", re.I)

UNDECIDED = re.compile(r"(?:don'?t|do not) know what to (?:eat|order)|em tinalo (?:ardham|artham|teliyadam)|kya khau.*(?:samajh|pata)", re.I)
PURI = re.compile(r"show me (?:puri|poori)", re.I)

def suggest(user_id, message, selection, query=""):
    found = commerce.search_dishes(user_id, query=query, limit=40).get("dishes", [])
    picks = list({d["name" if query else "category"]: d for d in sorted(found, key=lambda d: -d["rating"])}.values())[:3]
    if not picks:
        return None
    lang = i18n.style(message)
    head = {"rte": "Ivi try cheyyochu (rating batti):", "rhi": "Ye try kar sakte hain (rating ke hisaab se):"}.get(lang, "Here are some highly rated options that fit your profile:")
    text = head + " " + "; ".join(f"{d['name']} at {d['restaurant_name']}, ₹{d['price']:g}" for d in picks)
    selection.pop("picked", None)
    selection.update(city=commerce.get_user_profile(user_id)["city"], choices=picks, args={})
    return {"type": "final", "reply": text, "preview": None, "tool_events": [], "selection": selection}

def run(user_id, message, selection):
    if NOW.fullmatch(message.strip()):
        period = meal_period(datetime.now(timezone(timedelta(hours=5, minutes=30))).hour)
        profile = commerce.get_user_profile(user_id)
        choices = []
        for term in MEALS[period]:
            hits = commerce.search_dishes(user_id, query=term, open_only=True,
                max_price=profile.get("default_budget") or profile.get("budget"), limit=10)["dishes"]
            dish = next((d for d in hits if term in d["name"].lower()), None)
            if dish and dish not in choices:
                choices.append(dish)
        selection.clear()
        selection.update(city=profile["city"],choices=choices,args={})
        reply = f"Suggestions for {period} (before fees): " + "; ".join(
            f"{d['name']} at {d['restaurant_name']} ₹{d['price']:g}" for d in choices)
        return {"type":"final","reply":reply if choices else "No matching meals right now. Which cuisine would you like?",
                "selection":selection,"preview":None,"tool_events":[]}
    if UNDECIDED.search(message):
        return suggest(user_id, message, selection)
    if PURI.fullmatch(message.strip(" .!?")):
        return suggest(user_id, message, selection, "puri")
    lang = i18n.style(message)
    def say(en, rte, rhi):
        text = rte if lang == "rte" else rhi if lang == "rhi" else en
        return {"type": "final", "reply": text, "preview": None, "tool_events": [], "selection": selection}
    cap = CAP.search(message)
    if cap:
        dish = selection.get("picked")
        if not dish or commerce.view_cart(user_id).get("items"):
            return say("Pick one dish with an empty cart, and I will check that limit. Nothing changed.", "Cart khaaliga unchi oka dish select cheyyandi. Emi marchaledu.", "Cart khaali rakhkar ek dish chuniye. Kuch nahi badla.")
        qty = 3 if cap[1].lower() in ("moodu", "three", "3") else 2
        limit = int(cap[2])
        commerce.add_to_cart(user_id, dish["id"], qty)
        total = commerce.view_cart(user_id)["total_amount"]
        if total > limit:
            commerce.clear_cart(user_id)
            return say(f"{qty} × {dish['name']} would total ₹{total:.2f}, over ₹{limit}, so I added nothing.", f"{qty} × {dish['name']} total ₹{total:.2f} avutundi, ₹{limit} datutundi. Anduke add cheyaledu.", f"{qty} × {dish['name']} ka total ₹{total:.2f} hoga, ₹{limit} se zyada. Kuch add nahi kiya.")
        return say(f"Added {qty} × {dish['name']}. Total ₹{total:.2f}, within ₹{limit}.", f"{qty} × {dish['name']} add chesanu. Total ₹{total:.2f}, ₹{limit} lopale.", f"{qty} × {dish['name']} add kiya. Total ₹{total:.2f}, ₹{limit} ke andar.")
    if FEES.search(message):
        cart = commerce.view_cart(user_id)
        if not cart.get("items"):
            return say("Your cart is empty. Delivery fee and GST appear once you add a dish.", "Cart khaaliga undi. Dish add chesaka delivery fee, GST kanipistayi.", "Cart khaali hai. Dish add karne par delivery fee aur GST dikhenge.")
        nums = f"delivery ₹{cart['delivery_fee']:.2f}, GST ₹{cart['tax']:.2f}"
        return say(f"Your current fees: {nums}. GST is charged on the order, separately from delivery.", f"Mee charges: {nums}. GST, delivery veru veru.", f"Aapke charges: {nums}. GST aur delivery alag hain.")
    if OFF.search(message) and not re.search(r"\b(food|dish|order|eat)\b", message, re.I):
        return say("I can't help with that here. I can help you choose food, manage your cart and track orders.", "Adi nenu cheppalenu. Food, cart, order vishayallo help chestanu.", "Yeh main nahi bata sakta. Food, cart aur order mein madad kar sakta hoon.")
    return None
