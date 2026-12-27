// One stream per active order, even if a thread has multiple cards for it.
const genieStreams = new Map();
function stopGenieTracking() {
  for (const stream of genieStreams.values()) stream.close();
  genieStreams.clear();
}
function syncGenieTracking() {
  if (state.view !== "genie" || !state.token) return stopGenieTracking();
  const cards = () => Array.from(document.querySelectorAll("#chat-messages .order-success-card[data-order-id]"));
  const ids = new Set(cards().filter(c => !["CANCELLED","DELIVERED"].includes(c.dataset.stage)).map(c => c.dataset.orderId));
  for (const [id, stream] of genieStreams) {
    if (!ids.has(id)) { stream.close(); genieStreams.delete(id); }
  }
  for (const id of ids) {
    if (genieStreams.has(id)) continue;
    const token = state.token;
    const stream = watchOrder(id, order => {
      if (token !== state.token || order.id !== id || state.view !== "genie") return;
      for (const card of cards()) {
        if (card.dataset.orderId !== id) continue;
        const template = document.createElement("template");
        template.innerHTML = renderOrderSuccessCardHtml({...order, tracking:true}).trim();
        const next = template.content.firstElementChild;
        wireOrderSuccessButtons(next, order);
        card.replaceWith(next);
      }
    }, () => genieStreams.delete(id));
    genieStreams.set(id, stream);
  }
}
new MutationObserver(syncGenieTracking).observe(document.querySelector("#chat-messages"), {childList:true,subtree:true});
