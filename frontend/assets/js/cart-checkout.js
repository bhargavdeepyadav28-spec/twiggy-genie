// Twiggy Genie: cart-checkout. Shares global scope; load order is set in index.html.
  // --- Cart & Preview Confirmation ---

  async function refreshCart() {
    if (!state.user) return;
    try {
      state.cart = await api("/api/cart");
      $("#cart-badge").textContent = String(state.cart.item_count || 0);
      if (!$("#cart-drawer-backdrop").classList.contains("hidden")) {
        renderCartDrawer();
      }
    } catch (e) {
      console.error(e);
    }
  }

  async function addToCart(dishId, qty = 1) {
    if (!requireAuth("Sign in to add items to your cart.")) return;
    try {
      state.cart = await api("/api/cart/items", {
        method: "POST",
        body: JSON.stringify({ dish_id: dishId, quantity: qty }),
      });
      state.pendingPreview = null;
      $("#cart-badge").textContent = String(state.cart.item_count);
      toast("Added to cart!", "success");
      if (!$("#cart-drawer-backdrop").classList.contains("hidden")) renderCartDrawer();
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.data?.error_code === "DIFFERENT_RESTAURANT") {
        if (confirm(`${err.message}\n\nClear cart and add this item instead?`)) {
          await api("/api/cart", { method: "DELETE" });
          return addToCart(dishId, qty);
        }
        return;
      }
      toast(err.message, "error");
    }
  }

  async function updateCartQty(dishId, qty) {
    try {
      state.cart = await api(`/api/cart/items/${encodeURIComponent(dishId)}`, {
        method: "PUT",
        body: JSON.stringify({ dish_id: dishId, quantity: qty }),
      });
      state.pendingPreview = null;
      $("#cart-badge").textContent = String(state.cart.item_count);
      renderCartDrawer();
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  async function clearCart() {
    try {
      state.cart = await api("/api/cart", { method: "DELETE" });
      state.pendingPreview = null;
      $("#cart-badge").textContent = "0";
      renderCartDrawer();
      toast("Cart cleared.", "info");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  function openCartDrawer() {
    $("#toast-container").replaceChildren();
    if (!requireAuth("Sign in to view your cart.")) return;
    $("#cart-drawer-backdrop").classList.remove("hidden");
    refreshCart();
    renderCartDrawer();
  }

  function renderCartDrawer() {
    const body = $("#cart-drawer-body");
    const footer = $("#cart-drawer-footer");
    const cart = state.cart;

    $("#friends-start").textContent=cart?.items?.length?"Invite friends":"Choose a restaurant";
    $("#friends-resume").hidden=!state.activeGroupCode;
    if (!cart || !cart.items.length) {
      $("#cart-rest-label").textContent = "Your cart is empty";
      body.innerHTML = `<div class="empty-state"><h3>Hungry?</h3><p>Add safe dishes from Explore or ask Genie to build your meal.</p></div>`;
      footer.innerHTML = "";
      return;
    }

    $("#cart-rest-label").textContent = `${cart.restaurant_name} · ~${cart.eta_minutes} min ETA`;
    body.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:10px">
        ${cart.items
          .map(
            (it) => `
          <div class="menu-item-row">
            <div>
              <button type="button" class="dish-link" data-cart-detail="${esc(it.dish_id)}">${esc(it.name)}</button>
              <div class="muted-sm">${formatINR(it.unit_price)} each · ${spiceLabel(it.spice_level)}</div>
            </div>
            <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px">
              <div class="qty-stepper">
                <button type="button" data-qty-dish="${esc(it.dish_id)}" data-qty-val="${it.quantity - 1}">−</button>
                <span>${it.quantity}</span>
                <button type="button" data-qty-dish="${esc(it.dish_id)}" data-qty-val="${it.quantity + 1}">+</button>
              </div>
              <span class="muted-sm"><strong>${formatINR(it.line_total)}</strong></span>
            </div>
          </div>`
          )
          .join("")}
      </div>
      <div class="checkout-address-card">
        <div>
          <span class="mini-label" style="margin-bottom:2px">Delivering to</span>
          <div class="checkout-addr-text">${esc(cart.delivery_address)}</div>
        </div>
        <button type="button" class="btn btn-outline btn-sm" id="cart-change-address-btn">Change</button>
      </div>
      <div class="checkout-instructions-wrap">
        <label for="cart-delivery-instructions" class="mini-label">Delivery instructions <span class="muted-sm">(optional)</span></label>
        <input type="text" id="cart-delivery-instructions" maxlength="200" placeholder="e.g. Ring bell once, call on arrival" value="${esc(state.checkoutInstructions || "")}" />
      </div>
      <div style="margin-top:14px;font-size:0.9rem;display:flex;flex-direction:column;gap:4px">
        <div class="preview-line"><span class="muted-sm">Subtotal</span><span>${formatINR(cart.subtotal)}</span></div>
        <div class="preview-line"><span class="muted-sm">Delivery fee</span><span>${formatINR(cart.delivery_fee)}${cart.delivery_fee === 0 ? ` <span class="badge veg" style="font-size:0.68rem">Free</span>` : ""}</span></div>
        <div class="preview-line"><span class="muted-sm">GST (5%)</span><span>${formatINR(cart.tax)}</span></div>
        <div class="preview-line preview-total"><span>Total</span><span>${formatINR(cart.total_amount)}</span></div>
      </div>
      <div class="sim-checkout-note">Simulated checkout &amp; payment — no real money is charged and no physical delivery is dispatched.</div>
      ${
        state.pendingPreview
          ? `
        <div class="preview-card">
          <h4>Order ready to confirm</h4>
          <p class="muted-sm">Please review your items, total, and address above before placing.</p>
          ${
            state.pendingPreview.requires_extra_confirmation
              ? `<div class="high-value-warning">High-value order (above ₹${state.meta.high_value_threshold}). Extra confirmation required.</div>
                 <label class="checkbox-inline" style="margin-top:8px"><input type="checkbox" id="cart-hv-confirm-check" /><span>I explicitly confirm placing this ₹${state.pendingPreview.total_amount.toFixed(2)} order.</span></label>`
              : ""
          }
        </div>`
          : ""
      }
    `;

    $("#cart-change-address-btn")?.addEventListener("click", () => {
      $("#cart-drawer-backdrop").classList.add("hidden");
      $("#city-modal-backdrop").dataset.fromCart="yes";
      openCityModal();
    });
    $("#cart-delivery-instructions")?.addEventListener("input", (e) => {
      state.checkoutInstructions = e.target.value;
    });

    body.querySelectorAll("[data-qty-dish]").forEach((btn) =>
      btn.addEventListener("click", () =>
        updateCartQty(btn.dataset.qtyDish, Number(btn.dataset.qtyVal))
      )
    );

    if (state.pendingPreview) {
      footer.innerHTML = `
        <div style="display:flex;gap:8px">
          <button class="btn btn-outline btn-sm" id="cart-clear-btn" type="button">Clear</button>
          <button class="btn btn-primary" style="flex:1" id="cart-place-order-btn" type="button">
            Confirm & place order (${formatINR(state.pendingPreview.total_amount)})
          </button>
        </div>`;
      $("#cart-place-order-btn").addEventListener("click", placeOrderFromCart);
    } else {
      footer.innerHTML = `
        <div style="display:flex;gap:8px">
          <button class="btn btn-outline btn-sm" id="cart-clear-btn" type="button">Clear</button>
          <button class="btn btn-primary" style="flex:1" id="cart-preview-btn" type="button">
            Preview order (${formatINR(cart.total_amount)})
          </button>
        </div>`;
      $("#cart-preview-btn").addEventListener("click", previewOrderFromCart);
    }
    $("#cart-clear-btn")?.addEventListener("click", clearCart);
  }

  async function previewOrderFromCart() {
    try {
      state.pendingPreview = await api("/api/orders/preview", {
        method: "POST",
        body: JSON.stringify({}),
      });
      renderCartDrawer();
      toast("Preview ready. Confirm to place your order.", "info");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  async function placeOrderFromCart() {
    if (!state.pendingPreview || state.placingOrder) return;
    const hvRequired = Boolean(state.pendingPreview.requires_extra_confirmation);
    const hvChecked = Boolean($("#cart-hv-confirm-check")?.checked);
    if (hvRequired && !hvChecked) {
      toast("Please tick the high-value confirmation box first.", "error");
      return;
    }
    state.placingOrder = true;
    $("#cart-place-order-btn").disabled = true;
    try {
      const order = await api("/api/orders", {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: state.pendingPreview.confirmation_id,
          delivery_instructions: state.checkoutInstructions || "",
          confirm_high_value: hvRequired ? hvChecked : false,
        }),
      });
      state.pendingPreview = null;
      state.checkoutInstructions = "";
      disableAllPreviewConfirmButtons();
      await refreshCart();
      state.trackedOrderId = order.id;
      toast(`Order ${order.id} placed!`, "success");
      // Keep cart drawer open showing the animated order-success card + Track Order CTA
      $("#cart-rest-label").textContent = `Order confirmed · ${order.restaurant_name}`;
      const body = $("#cart-drawer-body");
      const footer = $("#cart-drawer-footer");
      body.innerHTML = renderOrderSuccessCardHtml(order);
      wireOrderSuccessButtons(body, order);
      footer.innerHTML = `<button class="btn btn-outline btn-sm" style="width:100%" id="cart-success-close-btn" type="button">Done</button>`;
      $("#cart-success-close-btn")?.addEventListener("click", () => {
        $("#cart-drawer-backdrop").classList.add("hidden");
        renderCartDrawer();
      });
      if (state.view === "orders") loadOrders();
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
      if (["CART_MODIFIED", "CONFIRMATION_INVALIDATED", "CONFIRMATION_EXPIRED"].includes(err.data?.error_code)) {
        state.pendingPreview = null;
        renderCartDrawer();
      }
    } finally {
      state.placingOrder = false;
      if ($("#cart-place-order-btn")) $("#cart-place-order-btn").disabled = false;
    }
  }

