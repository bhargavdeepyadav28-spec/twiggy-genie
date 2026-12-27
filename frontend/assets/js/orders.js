// Twiggy Genie: orders. Shares global scope; load order is set in index.html.
  // --- Orders & Live SSE Tracking ---

  async function loadOrders() {
    const list = $("#orders-list");
    const empty = $("#orders-empty");
    const tracker = $("#active-order-tracker");

    if (!state.user) {
      tracker.classList.add("hidden");
      list.innerHTML = "";
      empty.classList.remove("hidden");
      empty.querySelector("h3").textContent = "Sign in to track your orders";
      return;
    }

    try {
      const res = await api("/api/orders");
      const orders = res.orders || [];
      if (!orders.length) {
        tracker.classList.add("hidden");
        list.innerHTML = "";
        empty.classList.remove("hidden");
        return;
      }
      empty.classList.add("hidden");

      const active =
        orders.find((o) => o.id === state.trackedOrderId) ||
        orders.find((o) => !["DELIVERED", "CANCELLED"].includes(o.status)) ||
        orders[0];
      renderTrackerCard(active);
      state.orderEventSource?.close();
      if (!["DELIVERED", "CANCELLED"].includes(active.status)) {
        connectOrderSSE(active.id);
      }

      list.innerHTML = orders
        .map(
          (o) => `
          <div class="order-card">
            <div>
              <div class="tag-row" style="margin-bottom:6px">
                <code>${esc(o.id)}</code>
                <span class="badge ${o.status === "DELIVERED" ? "veg" : o.status === "CANCELLED" ? "allergen" : "accent"}">${esc(o.status)}</span>
              </div>
              <strong>${esc(o.restaurant_name)}</strong>
              <p class="muted-sm">${o.items.map((i) => `${i.quantity}× ${esc(i.dish_name)}`).join(", ")}</p>
              <p class="muted-sm">Total ${formatINR(o.total_amount)} · ${esc(o.delivery_address)}</p>
            </div>
            <div style="display:flex;gap:8px;align-items:center">
              <button class="btn btn-outline btn-sm" data-track-id="${esc(o.id)}">Live track</button>
              ${o.can_cancel ? `<button class="btn btn-danger btn-sm" data-cancel-id="${esc(o.id)}">Cancel</button>` : ""}
            </div>
          </div>`
        )
        .join("");

      list.querySelectorAll("[data-track-id]").forEach((btn) =>
        btn.addEventListener("click", () => {
          state.trackedOrderId = btn.dataset.trackId;
          const found = orders.find((o) => o.id === btn.dataset.trackId);
          if (found) renderTrackerCard(found);
          state.orderEventSource?.close();
          if (found && !["CANCELLED","DELIVERED"].includes(found.status)) connectOrderSSE(btn.dataset.trackId);
        })
      );
      list.querySelectorAll("[data-cancel-id]").forEach((btn) =>
        btn.addEventListener("click", () => cancelOrder(btn.dataset.cancelId))
      );
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  function renderTrackerCard(order) {
    const tracker = $("#active-order-tracker");
    tracker.classList.remove("hidden");
    const stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
    const curIdx = stages.indexOf(order.status);
    tracker.innerHTML = `
      <div class="section-head-row">
        <div>
          <span class="badge accent">SSE Live Tracking</span>
          <h2 style="margin-top:6px">${esc(order.restaurant_name)} · <code>${esc(order.id)}</code></h2>
          <p class="muted-sm">
            ${
              order.status === "CANCELLED"
                ? `Cancelled (${esc(order.cancel_reason || "by user")})`
                : order.status === "DELIVERED"
                ? "Delivered safely! Enjoy your meal."
                : `Status: ${esc(order.status)} · ~${order.remaining_minutes} min remaining`
            }
          </p>
        </div>
        ${order.can_cancel ? `<button class="btn btn-danger btn-sm" id="tracker-cancel-btn">Cancel order</button>` : ""}
      </div>
      ${
        order.status === "CANCELLED"
          ? `<div class="high-value-warning" style="background:var(--danger-soft);color:var(--danger)">This order has been cancelled.</div>`
          : `<div class="progress-steps">
              ${stages
                .map(
                  (st, i) =>
                    `<div class="progress-step ${i < curIdx ? "done" : i === curIdx ? "current" : ""}">${st.replaceAll("_", " ")}</div>`
                )
                .join("")}
            </div>`
      }
      <p class="muted-sm">${esc(order.delivery_instructions || "")}</p>
      <p class="muted-sm">Delivering to ${esc(order.delivery_address)} · Total ${formatINR(order.total_amount)}</p>
    `;
    $("#tracker-cancel-btn")?.addEventListener("click", () => cancelOrder(order.id));
  }

  function connectOrderSSE(orderId) {
    state.orderEventSource?.close();
    state.orderEventSource = watchOrder(orderId, renderTrackerCard, () => {
      state.orderEventSource = null;
      loadOrders();
    });
  }

  function watchOrder(orderId, update, complete) {
    if (!state.token) return;
    const controller = new AbortController();
    let retry;
    const stream = { close() { clearTimeout(retry); controller.abort(); } };
    async function watch() {
      try {
        const res = await fetch("/api/orders/" + encodeURIComponent(orderId) + "/stream", {
          headers: { Authorization: "Bearer " + state.token }, signal: controller.signal
        });
        if ([401,403,404].includes(res.status)) {
          toast("Tracking unavailable. Refresh your order history.");
          return;
        }
        if (!res.ok) throw Error("Stream interrupted");
        const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
        let buffer = "";
        while (!controller.signal.aborted) {
          const {value, done} = await reader.read();
          if (done) break;
          buffer = (buffer + value).replace(/\r\n/g, "\n");
          const events = buffer.split("\n\n");
          buffer = events.pop();
          for (const event of events) {
            const data = event.split("\n").find(line => line.startsWith("data:"));
            if (!data || controller.signal.aborted) continue;
            if (/event:\s*error/.test(event)) { stream.close(); return; }
            update(JSON.parse(data.slice(5)));
            if (/event:\s*complete/.test(event)) {
              stream.close();
              complete();
              return;
            }
          }
        }
      } catch (err) {
      if (err.name === "AbortError") return;
        if (controller.signal.aborted) return;
      }
      if (!controller.signal.aborted) retry = setTimeout(watch, 4000);
    }
    watch();
    return stream;
  }

  async function cancelOrder(orderId) {
    if (!confirm(`Cancel order ${orderId}?`)) return;
    try {
      await api(`/api/orders/${encodeURIComponent(orderId)}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled by user via web app" }),
      });
      toast(`Order ${orderId} cancelled.`, "info");
      loadOrders();
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

