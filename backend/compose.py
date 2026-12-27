"""Corrections, mixed-language phrasing and several instructions in one message.
Never produces an order confirmation or placement command."""
import re
from . import cart_chat, talk

FILLER = r"^(?:(?:wait|actually|sorry|ok|okay|arey|arre|bro|no wait|hmm|please)[, ]+)+"
REWRITES = (
    (r"(?:naku |naa )?(.+?) tinalani (?:undi|undhi)", r"show me \1"),
    (r"(?:rendu|do) (?:kavali|chahiye)", "make it two"),
    (r"(second|first|third) one (?:kavali|chahiye)", r"price of the \1 one"),
    (r"(?:dhani|daani|dani) kanna (?:takkuva|thakkuva) price lo (?:undha|unda)", "is there anything cheaper"),
    (r"na order inka (?:enduku )?(?:raledhu|raledu|ravaledhu)", "na order ekkada undi"),
    (r"(?:delivery )?(?:charges? )?(?:tho |ke saath |ke sath )?(?:kalipi |mila ?ke )(?:total )?(?:entha|enta|kitna)(?: hua| avuthundi)?", "what is my total"),
    (r"(?:dhani|daani|dani|uska|iska) (?:price|rate) (?:entha|enta|kitna)(?: hai)?", "i want this"),
    (r"(?:first|modati|pehla) (?:option|one|dhi) (?:bagundhi|bagundi|accha hai)", "price of the first one"),
    (r"(?:second|rendo|dusra) (?:option|one|dhi) (?:bagundhi|bagundi|accha hai)", "price of the second one"),
    (r"(?:na|naa) order (?:ekkada|yekkada) (?:undhi|undi|vundi|undhe)", "na order ekkada undi"),
    (r"(?:chicken|non[- ]?veg) (?:vaddu|nahi chahiye)[, ]+veg (?:chupinchu|dikhao)", "show me veg food"),
    (r"(?:cart lo |cart mein )?(?:add )?chey+i? (?:idhi|adi)", "add it to my cart"),
)

def rewrite(text):
    t = re.sub(FILLER, "", text.strip().strip(" .!?"), flags=re.I)
    for pattern, english in REWRITES:
        if re.fullmatch(pattern, t, re.I):
            return re.sub(pattern, english, t, flags=re.I)
    return t if t.lower() != text.strip().strip(" .!?").lower() and _known(t) else text

def _known(part):
    p = talk.canonical(part).lower()
    return bool(cart_chat.parse(p) or talk.parse(p) or re.fullmatch(r"add (?:it|this|the (?:first|second|third) one)(?: to my cart)?", p))

def split(text):
    """Return the steps only when every one is a recognised, non-checkout command."""
    parts = [rewrite(p) for p in re.split(r"\s*(?:,? and then |,? then |,? and |; )\s*", text.strip(" .!?")) if p]
    safe = len(parts) > 1 and all(_known(p) and not re.search(r"\b(confirm|place|cancel)\b", p, re.I) for p in parts)
    return [talk.canonical(p) for p in parts] if safe else [rewrite(text)]
