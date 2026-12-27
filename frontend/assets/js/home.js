// Twiggy Genie: home. Shares global scope; load order is set in index.html.
  // --- Recommendations (Home Bonus) ---

  const dishCache = new Map();
  // Home shortcuts and the Genie side panel.
  $("#home-categories-section")?.insertAdjacentHTML("beforebegin", '<nav class="quick-grid" aria-label="Shortcuts">' + [["✨", "Ask Genie", "Type or speak", 'data-go=""'], ["👥", "Order with Friends", "Create or join", "data-friends"], ["🔁", "Reorder", "Review your last meal", 'data-go="reorder my last meal"'], ["🛵", "Track order", "Live status", 'data-go="track my order"']].map(([icon, title, sub, attr]) => `<button type="button" class="quick-tile" ${attr}><span>${icon}</span><b>${title}</b><small>${sub}</small></button>`).join("") + "</nav>");
  $("#view-genie .genie-layout")?.insertAdjacentHTML("beforeend", '<aside class="genie-side"><h3>Try asking</h3>' + ["Show me dosa", "Naku spicy food kavali", "Which is cheapest", "Show my cart", "Track my order"].map((q) => `<button type="button" data-chat-say="${q}">${q}</button>`).join("") + "<p>Genie previews every order. Nothing is placed until you confirm.</p></aside>");
  document.addEventListener("click", (e) => {
    const go = e.target.closest("[data-go]");
    if (!go) return;
    location.hash = "#genie";
    if (go.dataset.go) setTimeout(() => sendGenieMessage(go.dataset.go), 400);
  });

  function openDishDetail(d) {
    const box = document.createElement("dialog");
    box.className = "dish-detail";
    box.innerHTML = `<div class="dish-head"><button type="button" data-x>← Back</button><button type="button" data-x aria-label="Close">✕</button></div>
      <img src="${esc(dishImage(d.name, d.restaurant_cuisine, d.category))}" alt="Illustration of ${esc(d.name)}">
      <small>Illustration</small><h3>${esc(d.name)}</h3><p>${esc(d.restaurant_name)}</p>
      <p>${formatINR(d.price)}${esc([d.rating && '★ '+d.rating,d.eta_minutes && d.eta_minutes+' min',d.distance_km!=null && d.distance_km+' km'].filter(Boolean).map(x=>' · '+x).join(''))}</p>
      <p>${dietBadge(d.veg_type, d.jain_friendly)} ${spiceLabel(d.spice_level)}</p>
      ${d.description ? `<p>${esc(d.description)}</p>` : ""}
      <p>Listed allergens: ${esc((d.allergens || []).join(", ") || "none listed")}</p>
      ${state.user ? '<label>Quantity <input type="number" min="1" max="10" value="1"></label> <button type="button" class="btn btn-primary" data-add>Add to cart</button> <button type="button" class="btn btn-outline" data-group>Add to group order</button>' : "<p>Sign in to add this dish.</p>"}`;
    if(state.user){
      const order=document.createElement("button");
      order.type="button"; order.className="btn btn-primary"; order.textContent="Order now";
      box.querySelector("[data-add]").after(order);
      order.onclick=async()=>{
        if(!box.querySelector("input").reportValidity())return;
        order.disabled=true;
        try{
          state.cart=await api("/api/cart/items",{method:"POST",body:JSON.stringify({dish_id:d.id,quantity:Number(box.querySelector("input").value)})});
          $("#cart-badge").textContent=String(state.cart.item_count);
          box.close();
          await openCartDrawer();
          await previewOrderFromCart();
        }catch(err){toast(err.message,"error");}finally{order.disabled=false;}
      };
    }
    box.addEventListener("click", (e) => {
      if (e.target.matches("[data-x]")) dismiss();
      if(e.target.matches("[data-add],[data-group]") && !box.querySelector("input").reportValidity())return;
      if (e.target.matches("[data-group]")) {
        const quantity = Math.min(10, Math.max(1, Number(box.querySelector("input").value) || 1));
        box.close();
        (async () => {
          try {
            const g = await api("/api/groups", { method: "POST", body: JSON.stringify({ restaurant_id: d.restaurant_id }) });
            await api(`/api/groups/${g.code}/items`, { method: "POST", body: JSON.stringify({ participant_name: state.user.name.split(" ")[0], dish_id: d.id, quantity }) });
            openGroupOrder(g.code);
          } catch (err) { toast(err.message, "error"); }
        })();
      }
      if (e.target.matches("[data-add]")) {
        addToCart(d.id, Math.min(10, Math.max(1, Number(box.querySelector("input").value) || 1)));
        box.close();
      }
    });
    box.addEventListener("close", () => box.remove());
    // Put the action buttons in one sticky bar at the bottom.
    const add = box.querySelector("[data-add]");
    if (add) {
      const bar = document.createElement("div");
      bar.className = "dish-actions";
      add.before(bar);
      bar.append(...box.querySelectorAll(".btn"));
    }
    // Browser Back, Escape and the header buttons close the dialog without leaving the page.
    const y = scrollY;
    history.pushState({twiggy:true, dish:true}, "", location.href);
    const onPop = () => { box.close(); setTimeout(() => scrollTo(0, y), 0); };
    window.addEventListener("popstate", onPop, {once:true});
    const dismiss = () => history.back();
    box.addEventListener("cancel", (e) => { e.preventDefault(); dismiss(); });
    box.addEventListener("close", () => {
      window.removeEventListener("popstate", onPop);
    });
    document.body.append(box);
    box.showModal();
  }
  // Genie greeting and live cart strip. The backend cart is the source of truth.
  const hello = document.createElement("div"), strip = document.createElement("button");
  hello.className = "genie-hello";
  strip.type = "button";
  strip.className = "genie-cart";
  strip.hidden = true;
  strip.addEventListener("click", () => $("#open-cart-btn").click());
  $("#chat-messages")?.before(hello);
  $("#chat-form")?.before(strip);
  async function refreshGenieStrip() {
    if (!$("#view-genie")?.classList.contains("active")) return;
    const hour = new Date().getHours(), part = hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening";
    hello.textContent = `Good ${part}${state.user ? ", " + state.user.name.split(" ")[0] : ""}! What are you in the mood for?`;
    hello.hidden = !!document.querySelector("#chat-messages .msg");
    if (!state.user) return (strip.hidden = true);
    try {
      const cart = await api("/api/cart");
      strip.hidden = !cart.items.length;
      strip.textContent = `🛒 ${cart.items.reduce((n, i) => n + i.quantity, 0)} item(s) · ${formatINR(cart.total_amount)} · View cart`;
    } catch { strip.hidden = true; }
  }
  setInterval(refreshGenieStrip, 2500);

  let chatLocale="en";
  // Chat language affects speech, while controls retain their English labels.
  function rememberLanguage(text){
    if(/[\u0c00-\u0c7f]/.test(text))chatLocale="te";
    else if(/[\u0900-\u097f]/.test(text))chatLocale="hi";
    else if(/\b(naku|naaku|entha|dhi|rendu|kavali|pettu|chey|chupinchu|ekkada|vaddu)\b/i.test(text))chatLocale="rte";
    else if(/\b(karo|mujhe|chahiye|kitna|mera|dikhao|kahan|daalo)\b/i.test(text))chatLocale="rhi";
    else if(/^(show me |find |please show |i want )/i.test(text))chatLocale="en";
  }
  let lastCards = "";
  function appendDishChoices(wrap, selection) {
    const choices = selection?.choices || [], msg = wrap.querySelector(".msg-text");
    document.querySelectorAll(".quick-replies").forEach((n) => n.remove());
    const listed = /\d+\.\s.*₹/.test(msg?.innerText || "") || !!msg?.querySelector("li");
    const key = choices.map((d) => d.id).join();
    if (key && (listed || key !== lastCards)) {
      lastCards = key;
      msg?.querySelectorAll("li").forEach((li) => li.textContent.includes("₹") && li.remove());
      if (msg && /\d+\.\s.*₹/.test(msg.innerText)) {
        msg.textContent = msg.innerText.split("\n").filter((l) => !/^\s*\d+\.\s.*₹/.test(l)).join("\n");
        msg.style.whiteSpace = "pre-line";
      }
      const row = document.createElement("div");
      row.className = "chat-cards";
      for (const d of choices) {
        dishCache.set(String(d.id), d);
        const card = document.createElement("article");
        card.className = "chat-card";
        card.innerHTML = `<img loading="lazy" data-view-dish="${esc(d.id)}" src="${esc(dishImage(d.name, d.restaurant_cuisine, d.category))}" alt="${esc(d.name)}"><div><button type="button" class="dish-link" data-view-dish="${esc(d.id)}"><b>${esc(d.name)}</b></button><small>${esc(d.restaurant_name)}</small><small>★ ${esc(d.rating)} · ${esc(d.eta_minutes)} min</small><strong>${formatINR(d.price)}</strong><span class="qty"><button type="button" data-step="-1" aria-label="Fewer">−</button><output>1</output><button type="button" data-step="1" aria-label="More">+</button></span><button type="button" class="btn btn-outline btn-sm" data-add>Add to Cart</button><button type="button" class="btn btn-primary btn-sm" data-now>Order Now</button></div>`;
        card.addEventListener("click", async (e) => {
          const out = card.querySelector("output"), t = e.target;
          if (t.dataset.step) out.textContent = Math.min(10, Math.max(1, Number(out.textContent) + Number(t.dataset.step)));
          if (t.matches("[data-add]")) addToCart(d.id, Number(out.textContent));
          if (t.matches("[data-now]")) {
            t.disabled = true;
            try {
              await api("/api/cart/items", { method: "POST", body: JSON.stringify({ dish_id: d.id, quantity: Number(out.textContent) }) });
              sendGenieMessage("place my order");
            } catch (err) { toast(err.message, "error"); }
            t.disabled = false;
          }
        });
        row.append(card);
      }
      wrap.append(row);
    }
    const next = wrap.querySelector(".order-success-card, [data-confirm-prev]") ? [] : choices.length && listed ? ["Which is cheapest", "Which is fastest", "Show me something else"] : /cart/i.test(msg?.innerText || "") ? ["Cart total", "Show my cart", "Place my order"] : [];
    if (next.length) wrap.insertAdjacentHTML("beforeend", `<div class="quick-replies">${next.map(q => `<button type="button" data-chat-say="${q}">${q}</button>`).join("")}</div>`);
  }
  function openFriends() {
    $("#open-cart-btn").click();
    const panel = $("#friends");
    panel.open = true;
    panel.scrollIntoView({ block: "nearest" });
  }
  document.addEventListener("click", (e) => { if (e.target.closest("[data-friends]")) openFriends(); });

  document.addEventListener("click", (e) => {
    const say = e.target.closest("[data-chat-say]");
    if (say) sendGenieMessage(say.dataset.chatSay);
    const cartButton=e.target.closest("[data-cart-detail]");
    if(cartButton){
      const item=state.cart?.items?.find(i=>i.dish_id===cartButton.dataset.cartDetail);
      if(item)openDishDetail({...item,id:item.dish_id,price:item.unit_price,restaurant_name:state.cart.restaurant_name,restaurant_id:state.cart.restaurant_id});
    }
    const el = e.target.closest("[data-view-dish]");
    if (el && dishCache.has(el.dataset.viewDish)) openDishDetail(dishCache.get(el.dataset.viewDish));
  });

  function renderHomeDishCardHtml(d, subtitleExtra = "") {
    dishCache.set(String(d.id), d);
    const imgSrc = dishImage(d.name, d.restaurant_cuisine, d.category);
    const btnHtml = state.user
      ? `<button class="btn btn-primary btn-sm" data-add-dish="${esc(d.id)}">+ Add</button>`
      : `<button class="btn btn-outline btn-sm" data-guest-add-dish="${esc(d.id)}">Sign in</button>`;
    return `
      <div class="dish-card dish-card-with-img">
        <div class="dish-card-media" data-view-dish="${esc(d.id)}">
          <img src="${esc(imgSrc)}" alt="${esc(d.name)}" loading="lazy" />
          <span class="rating-chip">★ ${d.rating}</span>
        </div>
        <div class="dish-card-inner">
          <div>
            <div class="tag-row" style="margin-bottom:6px">
              ${dietBadge(d.veg_type, d.jain_friendly)}
              <span class="badge">${spiceLabel(d.spice_level)}</span>
            </div>
            <button type="button" class="dish-card-title dish-link" data-view-dish="${esc(d.id)}">${esc(d.name)}</button>
            <p class="muted-sm">${esc(d.restaurant_name)} · ${d.eta_minutes} min</p>
            ${subtitleExtra ? `<p class="muted-sm" style="margin-top:3px;font-size:0.76rem">${esc(subtitleExtra)}</p>` : ""}
          </div>
          <div class="dish-card-foot">
            <span class="price">${formatINR(d.price)}</span>
            ${btnHtml}
          </div>
        </div>
      </div>`;
  }

  function wireHomeDishButtons(container) {
    if (!container) return;
    container.querySelectorAll("[data-add-dish]").forEach((btn) =>
      btn.addEventListener("click", () => addToCart(btn.dataset.addDish, 1))
    );
    container.querySelectorAll("[data-guest-add-dish]").forEach((btn) =>
      btn.addEventListener("click", () => {
        toast("Sign in or create an account to add dishes safely with your diet & allergy locks.", "info");
        openAuthModal("register");
      })
    );
  }

  function renderRestSkeletons(count = 6) {
    return Array.from({ length: count })
      .map(
        () => `
        <div class="skeleton-card" aria-hidden="true">
          <div class="skeleton-media"></div>
          <div class="skeleton-body">
            <div class="skeleton-line w-70"></div>
            <div class="skeleton-line w-45"></div>
            <div class="skeleton-line w-90"></div>
          </div>
        </div>`
      )
      .join("");
  }

  function renderDishSkeletons(count = 4) {
    return Array.from({ length: count })
      .map(
        () => `
        <div class="skeleton-card" aria-hidden="true">
          <div class="skeleton-media dish"></div>
          <div class="skeleton-body">
            <div class="skeleton-line w-45"></div>
            <div class="skeleton-line w-70"></div>
            <div class="skeleton-line w-90"></div>
          </div>
        </div>`
      )
      .join("");
  }

  function showHomeSkeletons() {
    const rests = $("#home-top-rests-grid");
    const pop = $("#home-popular-dishes-grid");
    const recs = $("#home-recs-grid");
    if (rests) rests.innerHTML = renderRestSkeletons(6);
    if (pop) pop.innerHTML = renderDishSkeletons(8);
    if (recs) recs.innerHTML = renderDishSkeletons(4);
  }

  function renderHomeCuisinePills() {
    const box = $("#home-cuisine-pills");
    if (!box) return;
    const raw = state.meta.cuisines || [];
    const source = raw.length ? raw : CATEGORY_CAROUSEL_ITEMS.map((c) => c.label);
    const list = Array.from(new Set(source)).sort((a, b) => a.localeCompare(b));
    box.innerHTML = list
      .map(
        (c) =>
          `<button type="button" class="cuisine-pill-btn" data-home-cuisine="${esc(c)}">${esc(c)}</button>`
      )
      .join("");
    box.querySelectorAll("[data-home-cuisine]").forEach((btn) =>
      btn.addEventListener("click", () => {
        resetFilterState();
        setExploreMode("restaurants");
        const value = btn.dataset.homeCuisine;
        const dish = isDishCategory(value);
        if (dish) setExploreMode("dishes");
        else state.filters.cuisine = value;
        if ($("#explore-query")) $("#explore-query").value = dish ? value : "";
        switchView("explore");
      })
    );
  }

  async function loadHomeTopRestaurants(city, coords) {
    const grid = $("#home-top-rests-grid");
    if (!grid) return;
    if ($("#home-top-rests-title")) $("#home-top-rests-title").textContent = `Top-rated restaurants in ${city}`;
    grid.innerHTML = renderRestSkeletons(6);
    try {
      const params = new URLSearchParams({ city, include_closed: "false", limit: "6" });
      if (!state.user && coords.lat != null && coords.lng != null) {
        params.set("lat", String(coords.lat));
        params.set("lng", String(coords.lng));
      }
      const res = await api(`/api/restaurants?${params.toString()}`);
      const list = res.restaurants || [];
      if (!list.length) {
        grid.innerHTML = `
          <div class="section-state-box">
            <strong>No open restaurants in ${esc(city)} right now</strong>
            <p>Switch your delivery location in the top bar to browse nearby kitchens.</p>
          </div>`;
        return;
      }
      grid.innerHTML = list
        .map(
          (r) => `
          <article role="button" tabindex="0" class="rest-card" data-home-rest-id="${esc(r.id)}">
            <div class="rest-card-media">
              <img src="${esc(cuisineImage(r.cuisine))}" alt="${esc(r.cuisine)} dishes at ${esc(r.name)}" loading="lazy" />
              <span class="rating-chip">★ ${r.rating}</span>
            </div>
            <div class="rest-card-body">
              <div class="rest-card-top">
                <div>
                  <h3>${esc(r.name)}</h3>
                  <p class="muted-sm">${esc(r.cuisine)} · ${esc("₹".repeat(r.price_band))}</p>
                </div>
              </div>
              <div class="rest-meta">
                <span class="status-pill open">Open</span>
                <span>~${r.estimated_eta_minutes} min</span>
                <span>${r.distance_km} km</span>
              </div>
            </div>
          </article>`
        )
        .join("");
      grid.querySelectorAll("[data-home-rest-id]").forEach((card) =>
        card.addEventListener("click", () => openRestaurantMenu(card.dataset.homeRestId))
      );
    } catch {
      grid.innerHTML = `
        <div class="section-state-box">
          <strong>Couldn't load restaurants</strong>
          <p>Check your connection and try again.</p>
          <button class="btn btn-outline btn-sm" id="retry-home-rests" type="button">Retry</button>
        </div>`;
      $("#retry-home-rests")?.addEventListener("click", () => loadHomeTopRestaurants(city, coords));
    }
  }

  async function loadHomePopularDishes(city, coords) {
    const grid = $("#home-popular-dishes-grid");
    if (!grid) return;
    grid.innerHTML = renderDishSkeletons(8);
    try {
      const params = new URLSearchParams({ city, limit: "8" });
      if (!state.user && coords.lat != null && coords.lng != null) {
        params.set("lat", String(coords.lat));
        params.set("lng", String(coords.lng));
      }
      const endpoint = state.user ? `/api/dishes/search?${params.toString()}` : `/api/dishes/public?${params.toString()}`;
      const res = await api(endpoint);
      const list = res.dishes || [];
      if (!list.length) {
        grid.innerHTML = `
          <div class="section-state-box">
            <strong>No dishes available in ${esc(city)} right now</strong>
            <p>Try exploring another category or switching your location.</p>
          </div>`;
        return;
      }
      grid.innerHTML = list.map((d) => renderHomeDishCardHtml(d)).join("");
      wireHomeDishButtons(grid);
    } catch {
      grid.innerHTML = `
        <div class="section-state-box">
          <strong>Couldn't load popular dishes</strong>
          <p>Check your connection and try again.</p>
          <button class="btn btn-outline btn-sm" id="retry-home-dishes" type="button">Retry</button>
        </div>`;
      $("#retry-home-dishes")?.addEventListener("click", () => loadHomePopularDishes(city, coords));
    }
  }

  let activeHome;
  function loadRecommendations() {
    const key = JSON.stringify([state.user, currentActiveCity(), currentGuestCoords()]);
    if (activeHome?.key === key) return activeHome.promise;
    const promise = renderRecommendations().finally(() => {
      if (activeHome?.promise === promise) activeHome = null;
    });
    activeHome = {key,promise};
    return promise;
  }

  async function renderRecommendations() {
    const city = currentActiveCity();
    const coords = currentGuestCoords();
    const recsGrid = $("#home-recs-grid");
    const signinWrap = $("#home-recs-signin-wrap");

    // Populate top-rated restaurants and popular dishes in parallel
    const topRestsPromise = loadHomeTopRestaurants(city, coords);
    const popDishesPromise = loadHomePopularDishes(city, coords);

    if (recsGrid) {
      recsGrid.innerHTML = renderDishSkeletons(4);
      if (!state.user) {
        if ($("#home-recs-title")) $("#home-recs-title").textContent = `Quick picks in ${city}`;
        if (signinWrap) signinWrap.classList.remove("hidden");
        try {
          const params = new URLSearchParams({ city, max_eta: "28", limit: "4" });
          if (coords.lat != null && coords.lng != null) {
            params.set("lat", String(coords.lat));
            params.set("lng", String(coords.lng));
          }
          let res = await api(`/api/dishes/public?${params.toString()}`);
          let items = res.dishes || [];
          // Fallback without strict ETA cap so guests always see real dishes
          if (!items.length) {
            const fb = new URLSearchParams({ city, max_price: "250", limit: "4" });
            if (coords.lat != null && coords.lng != null) {
              fb.set("lat", String(coords.lat));
              fb.set("lng", String(coords.lng));
            }
            res = await api(`/api/dishes/public?${fb.toString()}`);
            items = res.dishes || [];
          }
          if (!items.length) {
            recsGrid.innerHTML = `
              <div class="section-state-box">
                <strong>No quick picks found in ${esc(city)}</strong>
                <p>Explore all restaurants to view the full menu.</p>
              </div>`;
          } else {
            recsGrid.innerHTML = items.map((d) => renderHomeDishCardHtml(d)).join("");
            wireHomeDishButtons(recsGrid);
          }
        } catch {
          recsGrid.innerHTML = `
            <div class="section-state-box">
              <strong>Couldn't load recommendations</strong>
              <button class="btn btn-outline btn-sm" id="retry-home-recs" type="button">Retry</button>
            </div>`;
          $("#retry-home-recs")?.addEventListener("click", loadRecommendations);
        }
      } else {
        if (signinWrap) signinWrap.classList.add("hidden");
        try {
          const res = await api("/api/recommendations?limit=4");
          const firstName = (state.user.name || "you").split(/\s+/)[0];
          if ($("#home-recs-title")) $("#home-recs-title").textContent = `${res.meal_slot} picks for ${firstName}`;
          const items = res.recommendations || [];
          if (!items.length) {
            recsGrid.innerHTML = `
              <div class="section-state-box">
                <strong>No personalized picks yet</strong>
                <p>Try browsing all dishes in ${esc(city)} or asking Genie for ideas.</p>
              </div>`;
          } else {
            recsGrid.innerHTML = items
              .map((d) => renderHomeDishCardHtml(d, d.recommendation_reason || ""))
              .join("");
            wireHomeDishButtons(recsGrid);
          }
        } catch {
          recsGrid.innerHTML = `
            <div class="section-state-box">
              <strong>Couldn't load recommendations</strong>
              <button class="btn btn-outline btn-sm" id="retry-home-recs" type="button">Retry</button>
            </div>`;
          $("#retry-home-recs")?.addEventListener("click", loadRecommendations);
        }
      }
    }

    await Promise.all([topRestsPromise, popDishesPromise]);
  }

