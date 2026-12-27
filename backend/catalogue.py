"""Derived menu metadata. Never rewrite the supplied competition files."""
import re
from difflib import get_close_matches
from functools import lru_cache

CATEGORIES = {
    "Biryani": "biryani",
    "Dosa": "dosa",
    "Idli": "idli",
    "Noodles": "noodles",
    "Parotta & Flatbreads": "paratha|parotta",
    "Fried Rice": "fried rice",
    "Chinese": "manchurian|kung pao|chilli paneer",
    "Salads & Bowls": "salad|bowl",
    "Seafood": "prawn|fish|crab",
    "Desserts": "brownie|custard|jamun|rasmalai|chikki",
    "Chaat": "chaat|pani puri|bhel puri",
    "Rolls & Wraps": "kathi roll",
    "Street Food": "pav|dabeli",
    "Breakfast & Tiffins": "medu vada|upma",
    "Healthy": "millet khichdi",
    "North Indian": "thali|jeera rice|chole bhature",
    "South Indian": "lemon rice|chettinad",
    "Curries & Gravies": "butter chicken|butter masala|kadai paneer|rogan josh|dal makhani",
}


def category_for(name):
    return next((cat for cat, pattern in CATEGORIES.items() if re.search(pattern, name, re.I)), "")


@lru_cache(maxsize=512)
def correct_token(token):
    terms = ("biryani","pizza","dosa","idli","burger","paneer","chicken","mutton","masala","dessert","noodles","coffee","juices","prawn","seafood","paratha","parotta","kebab","salad","momos","chinese","chocolate","sandwich","tandoori")
    if token in terms or not token.isalpha() or not 5 <= len(token) <= 13:
        return token
    match = get_close_matches(token,terms,n=1,cutoff=.86)
    return match[0] if match else token


def normalize_query(text):
    text = " ".join(text.lower().split())
    for pattern, value in [(r"bir[iy]a+n[iy]s?|biryanis|biryani|briyani", "biryani"),
                           ("dosas", "dosa"), ("idlis", "idli"), ("pizzas", "pizza"),
                           ("burgers", "burger"), ("momos", "momo")]:
        text = re.sub(r"\b(?:" + pattern + r")\b", value, text)
    aliases = {"briyani":"biryani","biryani":"biryani","biriyani":"biryani","biryni":"biryani","piza":"pizza","pizaa":"pizza","dosai":"dosa","dosae":"dosa","dhosha":"dosa","idly":"idli","jucie":"juice","juices":"juice"}
    return " ".join(aliases.get(t, correct_token(t)) for t in text.split())


def match_dish(clauses, params, query):
    """Require every term for named foods. Restaurant search has its own endpoint."""
    normalized = normalize_query(query)
    if query.lower().strip() in {k.lower() for k in CATEGORIES} | {"burgers","pizzas","momos"} or "&" in query or query.strip().lower() in ("juices","shakes") or normalized in ("north indian","south indian","street food","andhra meals","telangana specials","ice cream","fried rice"):
        clauses.append("lower(d.category)=?")
        params.append("juices & shakes" if query.lower().strip() in ("juices","shakes") else query.lower().strip())
        return
    if normalized == "biryani":
        clauses.append("instr(lower(d.name), 'biryani') > 0")
        return
    terms = normalized.split()
    if not terms or len(terms) > 12:
        clauses.append("0")
        return
    for term in terms:
        if term in ("pizza","burger","dosa","biryani","idli","momo"):
            clauses.append("instr(lower(d.name), ?)")
            params.append(term)
            continue
        if term in ("tea", "coffee", "chai", "juice", "shake"):
            if term == "tea":
                clauses.append("lower(d.category)='tea & coffee' AND (instr(lower(d.name),'chai') OR instr(lower(d.name),'tea'))")
            elif term in ("juice","shake"):
                clauses.append("lower(d.category)='juices & shakes' AND instr(lower(d.name),?)")
                params.append(term)
            else:
                clauses.append("instr(lower(d.name),?)")
                params.append(term)
            continue
        if term == "veg":
            clauses.append("d.veg_type='veg'")
            continue
        clauses.append("(instr(lower(d.name), ?) OR instr(lower(d.category), ?))")
        params.extend([term, term])

def match_category(clauses, params, cuisine):
    if cuisine.lower().strip() in ("biryani", "biryani rice"):
        match_dish(clauses, params, "biryani")
    else:
        clauses.append("instr(lower(d.category), ?)")
        params.append(cuisine.lower().strip())
