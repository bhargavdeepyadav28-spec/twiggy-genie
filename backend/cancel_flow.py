"""Two-step order cancellation for Genie chat. The direct MCP cancel_order tool is unchanged."""
import re
import time

from . import commerce

_pending: dict[tuple[str, str], tuple[str, float]] = {}  # (user, chat) -> (order id, expiry)
ASK = re.compile(r"(?:please )?cancel (?:my |the )?(?:latest |last )?(?:order(?: (ord-[a-z0-9]+))?|(ord-[a-z0-9]+))")
YES = {"confirm cancellation", "yes", "yes cancel it", "yes, cancel it", "yes cancel my order"}
NO = {"keep order", "no", "no keep it", "keep it"}
YES.update({"avunu cancel chey", "haan cancel karo", "అవును రద్దు చేయి", "हाँ रद्द करो"})
NO.update({"vaddu cancel cheyaku", "nahi rehne do", "వద్దు", "नहीं"})


async def handle(user_id, sid, message, invoke):
    """Return (reply, buttons) for a cancellation turn, or None for any other message."""
    text = message.lower().strip(" .!?")
    key = (user_id, sid)
    pending = _pending.pop(key, None)  # popped first, so consent is single use
    if pending and pending[1] > time.time():
        if text in NO:
            return "Your order is unchanged.", []
        if text in YES:
            # The backend rechecks ownership and whether the order can still be cancelled.
            res = await invoke(user_id, "cancel_order", {"order_id": pending[0]})
            if res.get("ok", True):
                return f"Order **{pending[0]}** has been cancelled.", []
            return f"Could not cancel order: {res.get('message')}", []
    asked = ASK.fullmatch(text)
    if not asked:
        return None
    wanted = (asked[1] or asked[2] or "").upper()
    order = next((o for o in commerce.list_orders(user_id)
                  if o["status"] not in ("CANCELLED", "DELIVERED") and (not wanted or o["id"].upper() == wanted)), None)
    if not order:
        return "You don't have an active order to cancel.", []
    _pending[key] = (order["id"], time.time() + 300)
    items = ", ".join(f"{i['quantity']} × {i.get('name') or i.get('dish_name')}" for i in order.get("items", []))
    return (f"{order.get('restaurant_name', '')}: {items}. Total ₹{order['total_amount']:.2f}, status {order['status']}. "
            "Are you sure you want to cancel this order?"), ["Confirm Cancellation", "Keep Order"]
