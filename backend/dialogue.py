"""Read-only discovery, selection context and explicit action routing."""
import re
from .catalogue import normalize_query
from .config import CITY_STATES
from .commerce import calculate_pricing

WORDS = {
    "బిర్యానీ":"biryani", "బిర్యాని":"biryani", "దోసె":"dosa", "దోస":"dosa", "పిజ్జా":"pizza",
    "చూపించు":"show", "చూపించండి":"show", "ఏ రాష్ట్రాల్లో":"which states", "ఎక్కడ":"where",
    "बिरयानी":"biryani", "पिज़्ज़ा":"pizza", "डोसा":"dosa", "दिखाओ":"show", "कहाँ":"where",
    "किन राज्यों":"which states", "के अंदर":"under", "సూచించు":"suggest",
    "ఇది కార్ట్‌లో వేయి":"add this to my cart", "इसे कार्ट में डालो":"add this to my cart",
}
FOODS = ("paneer biryani","chicken biryani","egg biryani","mutton biryani","veg biryani","masala dosa",
         "prawn curry","butter chicken","egg fried rice","fried rice","ice cream","biryani","dosa",
         "pizza","burger","idli","momo","noodles","juice","shake","coffee","chai","tea","dessert",
         "salad","chaat","paneer","paratha","parotta","kebab","roll","wrap","cake","chinese","seafood",
         "khichdi","thali","dal","tikka","curry","soup","chicken","rice","healthy","andhra meals",
         "telangana specials","south indian","north indian","street food","breakfast","bakery")

def interpret(raw):
    text = raw.lower().replace("’","'").strip()
    lang = "te" if re.search(r"[\u0c00-\u0c7f]|\b(chupinchu|chupinchandi|cheppu|ekkada|kavali)\b",text) else (
        "hi" if re.search(r"[\u0900-\u097f]|\b(dikhao|batao|chahiye|kahan|dikha)\b",text) else "en")
    for source, target in sorted(WORDS.items(),key=lambda pair:-len(pair[0])):
        text = text.replace(source," "+target+" ")
    text = re.sub(r"^please\s+", "", normalize_query(text)).strip(" .!")
    if re.search(r"\b(don't|dont|never|mat|nahi|not|no need|stop|without ordering|do nothing|instead|unless)\b|వద్దు|मत",text) and re.search(r"\b(add|order|place|remove|cancel|replace|clear|confirm|buy)\b",text):
        return "stop",text,lang
    if re.fullmatch(r"place (my |the )?order|checkout|check out|preview( my)? order|order preview|order kar do|order pettu|ఆర్డర్ చేయి|ऑर्डर करो",text):
        return "preview",text,lang
    if re.fullmatch(r"(view|show|what's in|check) (my |the )?cart\??|cart",text):
        return "cart",text,lang
    if re.search(r"order (ekkada|kahan)|time (is )?remaining|how much time|ऑर्डर कहाँ|ఆర్డర్ ఎక్కడ", raw.lower()):
        return "track",text,lang
    if re.match(r"^(track|where is my order|order status|mera order|kahan hai|cancel)\b",text):
        return "track",text,lang
    if re.search(r"\b(states?|cities|where|kahan|ekkada|rajyo|rashtrallo)\b",text):
        return "coverage",text,lang
    if re.match(r"^(yes|confirm|go ahead|okay|ok|sure|haan|place it|i confirm)\b",text):
        return "consent",text,lang
    if not text.endswith("?"):
        if re.fullmatch(r"(?:add|put) (?:this|it|that|(?:the )?(?:first|second|third)(?: one)?|[1-3])(?: (?:to|in) (?:my |the )?cart)?|(?:isko|idi) cart (?:mein daalo|lo add chey)",text):
            return "select",text,lang
        if re.match(r"^(remove|delete|replace|swap|clear|empty|hata do|badal do|double it|make it two|ek aur|add one more)\b",text):
            return "edit",text,lang
        if re.match(r"^(add|put)\s+",text):
            return "add",text,lang
        if re.match(r"^order\s+",text) and not re.match(r"^order (history|details|tracking|help|price|number|status|id|cancel|total|time|summary|info)\b",text):
            return "order",text,lang
    return "browse",text,lang


def filters(text, previous):
    food = next((f for f in FOODS if re.search(r"(?<!\w)"+re.escape(f)+r"s?(?!\w)",text)),None)
    follow = bool(re.search(r"\b(cheapest|cheaper|fastest|those|these|same|only|under|below|spicier|less spicy|which one)\b", text))
    args = dict(previous.get("args",{})) if not food and follow else {}
    if food:
        args["query"] = food
    budget = re.search(r"(?:rs\.?|inr|₹|under|below|budget|max|within)\s*(?:rs\.?|₹)?\s*(\d{1,6})(?!\d|\s*min)", text)
    if not budget:
        budget = re.search(r"(\d+)\s*(?:ke andar|tak|rupees|rs|లోపు|under|रुपये)",text)
    if budget:
        args["max_price"] = int(budget[1])
    eta = re.search(r"(\d+)\s*min",text)
    if eta:
        args["max_eta"]=int(eta[1])
    if "jain" in text:
        args["diet"]="jain"
    elif re.search(r"(?<!non )(?<!non-)\bveg(?:etarian)?\b",text):
        args["diet"]="veg"
    if "cheap" in text:
        args["sort_by"]="price_asc"
    if "fastest" in text:
        args["sort_by"]="eta"
    if re.search("less spicy|mild|not spicy|light",text):
        args.pop("min_spice",None)
        args["max_spice"]=2
    elif "spicy" in text:
        args.pop("max_spice",None)
        args["min_spice"]=3
    excludes = set(args.get("exclude_allergens",[]))
    if re.search(r"\b(no|avoid|without|allergic|free|allergy)\b",text):
        excludes.update(a for a in ("gluten","soy","dairy","peanut","egg","shellfish") if a in text)
        if "nut" in text:
            excludes.update(("peanut","tree_nut"))
        if "milk" in text:
            excludes.add("dairy")
    if excludes:
        args["exclude_allergens"]=sorted(excludes)
    return args

NUM = {w:i for i,w in enumerate("one two three four five six seven eight nine ten".split(),1)}

def followup(text, sel):
    """Resolve a reference to dishes already shown. None means not a follow-up."""
    choices = sel.get("choices") or []
    if not choices: return None
    from .talk import canonical
    t = canonical(text).lower().strip(" .!?")
    named = [d for d in choices if d["name"].lower() in t]
    idx = next((i for i,w in enumerate(("first","second","third")) if w in t and i < len(choices)), None)
    one = choices[idx] if idx is not None else named[0] if len(named)==1 else sel.get("picked") or (choices[0] if len(choices)==1 else None)
    t = re.sub(r"^(?:actually|wait|no)[, ]+", "", t)
    if t in ("vaddu okate pettu", "vaddu okati chalu"): t = "make it one"
    # Questions and short commands about the dish under discussion must not start a new search.
    if re.fullmatch(r"(?:is (?:it|this|that)(?: very)? spicy|(?:adhi|idi) spicy ga (?:untundha|undha))", t):
        return ("spice", one, 1)
    if sel.get("pending") and idx is not None and re.fullmatch(r"(?:the )?(?:first|second|third)(?: one)?", t):
        return ("add", one, sel["pending"])
    if idx is not None and t.startswith("tell me about"):
        return ("pick", one, 1)
    bare = re.fullmatch(r"add (\d{1,2}|" + "|".join(NUM) + r")", t)
    if bare: return ("add", one, int(NUM.get(bare[1], bare[1])))
    if t in ("cart lo add chey", "cart lo pettu", "add chey"):
        return ("add", one, sel.get("quantity", 1))
    q = re.fullmatch(r"(?:i want |make it |give me )(\d{1,2}|"+"|".join(NUM)+r")(?: please| of (?:them|these|it))?", t)
    if q: return ("qty", one, int(NUM.get(q[1], q[1]) or 1))
    if re.fullmatch(r"(?:add|put) (?:them|these|it|this|that|(?:the )?(?:first|second|third)(?: one)?)(?: (?:to|in) (?:my |the )?cart)?", t): kind="add"
    elif named and t.startswith("confirm "): kind="checkout"
    elif named and re.sub(r"^(?:i want |show (?:me )?)","",t) == named[0]["name"].lower(): kind="pick"
    elif t == "i want this": kind="pick"
    else: return None
    if len(named)>1 and idx is None: one=None
    return (kind, one, sel.get("quantity",1))

async def respond(call, action, text, lang, profile, prior):
    city = profile["city"]
    def say(reply, **extra):
        return {"type":"final","reply":reply,**extra}
    if action == "stop":
        return say("No changes made.")
    if action == "preview":
        result = await call("preview_order", {})
        if not result.get("ok"):
            return say(result.get("message","Add a dish before checkout."))
        return say(f"Review ₹{result['total_amount']:.2f} for {result['restaurant_name']}. Confirm only if the items and address are correct.",preview=result)
    if action == "cart":
        cart = await call("view_cart",{})
        return say(", ".join(f"{i['quantity']} × {i['name']}" for i in cart.get("items",[])) + f" · ₹{cart['total_amount']:.2f}" if cart.get("items") else "Your cart is empty.")
    hit = followup(text, prior)
    if hit:
        kind, dish, qty = hit
        if prior.get("city") != city:
            return say("Your location changed. Search again so I can check availability.")
        if not dish:
            ask = f"Which dish should I add {qty} of" if kind == "add" else "Which dish do you mean"
            names = ", ".join(d["name"] for d in prior["choices"])
            return say(f"{ask}: {names}?", selection=dict(prior, pending=qty if kind == "add" else None))
        sel = dict(prior, picked=dish, quantity=qty, pending=None)
        line = f"{dish['name']} · {dish['restaurant_name']} · ₹{dish['price']:g} · {dish['eta_minutes']} min"
        if kind == "spice":
            return say(f"{dish['name']}: spice level {dish.get('spice_level', 'not listed')} (higher is hotter).", selection=prior if not dish else sel)
        if kind in ("pick","qty"):
            return say(f"{line}. Quantity {qty}. Say “add it to my cart” when ready.", selection=sel)
        cart = await call("view_cart", {})
        if kind == "add" or not any(i.get("dish_id")==dish["id"] for i in cart.get("items",[])):
            added = await call("add_to_cart", {"dish_id":dish["id"], "quantity":qty})
            if not added.get("ok"):
                return say(added.get("message","Unable to update the cart."), selection=sel)
            if kind == "add":
                return say(f"Added {qty} × {dish['name']}. Cart total ₹{added['total_amount']:.2f}.", selection=sel)
        result = await call("preview_order", {})
        if not result.get("ok"):
            return say(result.get("message","Unable to preview the order."), selection=sel)
        return say(f"Review ₹{result['total_amount']:.2f}, then say “confirm my order”.", preview=result, selection=sel)
    args = filters(text,prior)
    if re.search(r"\bhealthi?er\b|\bhealthy\b", text):
        return say("The menu has no nutrition data, so I can't tell which dish is healthier. I can show something lighter or less spicy.", selection=prior)
    if action == "coverage":
        if not args.get("query"):
            return say("Which dish should I check?")
        areas = {}
        for location, state in CITY_STATES.items():
            result = await call("search_dishes",dict(args,city=location,limit=1))
            if not result.get("ok"):
                return say("Availability could not be verified. Please try again.")
            if result.get("dishes"):
                areas.setdefault(state,[]).append(location)
        label = {"te":"ప్రస్తుతం అందుబాటులో ఉంది","hi":"अभी उपलब्ध है","en":"Currently available for your preferences"}[lang]
        return say(label + " — " + "; ".join(f"{k} ({', '.join(v)})" for k,v in areas.items()) if areas else "No matching open kitchens for your preferences.")
    if action == "select":
        choices = prior.get("choices",[])
        index = 2 if re.search(r"third|3",text) else 1 if re.search(r"second|2",text) else 0
        if prior.get("city") != city or index >= len(choices) or (len(choices)>1 and not re.search(r"first|second|third|[123]",text)):
            return say("Which dish? Say “add the first one” or name a dish.",selection=prior)
        chosen = choices[index]
        args = prior.get("args",{})
    else:
        if not args and not re.search(r"\b(filling|different|food|lunch|dinner|breakfast|recommend|suggest|meal|something spicy)\b",text):
            return say("What would you like to eat? Name a cuisine, dish or budget. I can also help with your cart and orders.", selection=prior)
        # "I had X yesterday, suggest something different" means leave X out.
        eaten = re.search(r"\b(?:had|ate) (\w+).*\b(?:different|else)\b", text)
        if eaten:
            args.pop("query", None)
        if action == "add" and not args.get("query"):
            return say("Which dish should I add?")
        result = await call("search_dishes",dict(args,limit=50))
        if not result.get("ok"):
            return say(result.get("message","Search is unavailable."))
        matches = result["dishes"]
        if args.get("max_price") is not None:
            matches = [d for d in matches if calculate_pricing(d["price"])[2] <= args["max_price"]]
        if not matches and "for two" in text:
            return say(f"No matching dishes for two in {city}. Could you confirm whether another dish would work?")
        if not matches:
            return say(f"I couldn't find a matching dish in {city} with these filters. Would you like alternatives?")
        if eaten:
            matches = [d for d in matches if eaten[1] not in d["name"].lower()]
        # Meal requests should not be answered with drinks, desserts or snacks.
        if not args.get("query") and (eaten or re.search(r"\b(lunch|dinner|meal|filling)\b", text)):
            side = r"\b(chai|tea|coffee|juice|lassi|shake|soda|cola|water|mojito|smoothie|ice ?cream|kulfi|cake|sundae|brownie|jamun|halwa|pani puri)\b"
            matches = [d for d in matches if not re.search(side, d["name"], re.I)] or matches
        choices = matches[:3]
        if action == "add" and len(matches) == 1:
            chosen=choices[0]
        else:
            label={"te":"ఎంపికలు","hi":"ये विकल्प हैं","en":"Matches"}[lang]
            lines=[f"{label} · {city}"]
            for i,d in enumerate(choices,1):
                lines.append(f"{i}. {d['name']} · {d['restaurant_name']} · ₹{d['price']:g} · {d['eta_minutes']} min")
            if lang == "en" and ("for two" in text or text.startswith("get me ")):
                lines.append("Please confirm your choice" + (" and whether you want two portions." if "for two" in text else " before I add it."))
            else:
                lines.append({"te":"ఏది కావాలి?","hi":"कौन सा चाहिए?","en":"Which one would you like?"}[lang])
            return say("\n".join(lines),selection={"city":city,"choices":choices,"args":args})
    qty = re.search(r"\b(?:add|put) (\d+)\b",text)
    quantity=int(qty[1]) if qty else 1
    if args.get("max_price"):
        cart = await call("view_cart",{})
        if not cart.get("ok") or calculate_pricing(cart["subtotal"]+quantity*chosen["price"])[2] > args["max_price"]:
            return say("That exceeds your requested budget. Your cart is unchanged.")
    added = await call("add_to_cart",{"dish_id":chosen["id"],"quantity":quantity})
    if not added.get("ok"):
        return say(added.get("message","Unable to update the cart."))
    return say(f"Added {chosen['name']}. Cart total ₹{added['total_amount']:.2f}.")

