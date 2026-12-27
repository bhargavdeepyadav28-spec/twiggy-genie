// Twiggy Genie: restaurants. Shares global scope; load order is set in index.html.
  // --- Explore Restaurants & Dishes ---

  async function showOtherCities(query,city,seq) {
    if(!query || query.length>120) return;
    const box=$("#city-matches");
    try {
      const res=await api("/api/dishes/cities?"+new URLSearchParams({query}));
      if(seq!==requestNumber) return;
      const local=res.cities.some(row=>row.city===city);
      const others=res.cities.filter(row=>row.city!==city);
      if(!others.length) return;
      $("#explore-empty h3").textContent=local?"No matches with these preferences":"No open kitchen lists "+query+" in "+city;
      $("#explore-empty p").textContent=local?"Review your filters or try another category.":"Choose another food category for delivery here.";
      box.innerHTML='<strong></strong><p>See open menus in other cities. Choose a city to review the location before switching.</p>';
      box.querySelector("strong").textContent=local?"No matches with your filters":query+" is unavailable in "+city;
      for(const row of others){
        const btn=document.createElement("button");
        btn.className="btn btn-outline btn-sm";
        btn.textContent=row.city+" · "+row.matches;
        btn.onclick=()=>{
          openCityModal();
          const item=Array.from(document.querySelectorAll("[data-city-choice]")).find(el=>el.dataset.cityChoice===row.city);
          item?.click();
        };
        box.append(btn);
      }
      box.hidden=false;
    } catch { /* Keep the local empty state when coverage is unavailable. */ }
  }

  async function loadExplore() {
    $("#city-matches").hidden=true;
    if(!$("#explore-query").value.trim() && isDishCategory(state.filters.cuisine)){
      $("#explore-query").value=state.filters.cuisine;
      state.filters.cuisine="";
      setExploreMode("dishes");
    }
    const q = ($("#explore-query")?.value || "").trim();
    const city = currentActiveCity();
    syncCityLabels(city);
    const seq = ++requestNumber;
    if (state.exploreMode === "restaurants" && (state.filters.diet || state.filters.maxPrice || state.filters.spice)) {
      setExploreMode("dishes");
      toast("Showing dishes to apply the food filters.");
    }
    if (state.exploreMode === "dishes") state.filters.openOnly = true;
    const { cuisine, diet, maxPrice, minRating, spice, maxEta, openOnly } = state.filters;
    const route = new URLSearchParams({mode:state.exploreMode});
    if (q) route.set("q", q);
    for (const [k,v] of Object.entries(state.filters)) if (v !== "" && v !== true) route.set(k, String(v));
    if (state.view === "explore") history.replaceState(history.state, "", "#explore?" + route);
    updateFilterCountBadge();
    renderActiveFilterChips();

    const resultsEl = $("#explore-results");
    const emptyEl = $("#explore-empty");
    const guardBar = $("#explore-guardrail-bar");
    resultsEl.className = state.exploreMode === "dishes" ? "dish-grid" : "restaurant-grid";
    resultsEl.innerHTML =
      state.exploreMode === "dishes" ? renderDishSkeletons(8) : renderRestSkeletons(6);
    emptyEl.classList.add("hidden");

    if (state.user) {
      guardBar.classList.remove("hidden");
      guardBar.textContent = `Filtered for ${state.user.diet}${
        state.user.allergens.length ? ` · Avoiding ${state.user.allergens.join(", ")}` : ""
      } · Delivering to ${city}`;
    } else {
      guardBar.classList.add("hidden");
    }

    const coords = currentGuestCoords();
    if (state.exploreMode === "dishes") {
      const params = new URLSearchParams({ city, limit: "30" });
      if (q) params.set("query", q);
      if (cuisine) params.set("cuisine", cuisine);
      if (diet) params.set("diet", diet);
      if (maxPrice) params.set("max_price", maxPrice);
      if (minRating) params.set("min_rating", minRating);
      if (maxEta) params.set("max_eta", maxEta);
      if (spice === "mild") params.set("max_spice", "2");
      if (spice === "medium") { params.set("min_spice", "2"); params.set("max_spice", "3"); }
      if (spice === "spicy") params.set("min_spice", "3");
      if (!state.user && coords.lat != null && coords.lng != null) {
        params.set("lat", String(coords.lat));
        params.set("lng", String(coords.lng));
      }

      if (!state.user) {
        guardBar.classList.remove("hidden");
        guardBar.textContent = `Showing dishes in ${city}. Sign in to apply your diet and allergy filters.`;
      }

      try {
        const endpoint = state.user ? `/api/dishes/search?${params.toString()}` : `/api/dishes/public?${params.toString()}`;
        const res = await api(endpoint);
        if (seq !== requestNumber) return;
        resultsEl.className = "dish-grid";
        if (!res.dishes.length) {
          if (q && !diet && !spice && !maxPrice && !cuisine && !isDishCategory(q) && !/biryani|briyani/i.test(q)) {
            const restaurants = await api("/api/restaurants?" + new URLSearchParams({city,query:q,limit:"1"}));
            if (seq !== requestNumber) return;
            if (restaurants.restaurants?.length) {
              setExploreMode("restaurants");
              return loadExplore();
            }
          }
          resultsEl.innerHTML = "";
          emptyEl.classList.remove("hidden");
          emptyEl.querySelector("h3").textContent = "No matching dishes found";
          emptyEl.querySelector("p").textContent =
            q && isDishCategory(q) && !diet && !spice && !maxPrice && !maxEta && !cuisine ? "No open kitchen in " + city + " lists " + q + " in this catalogue. Other cities with matches appear below." : q ? "No matches for “" + q + "” in " + city + " with these filters. Try a different dish or clear filters." : "Try widening your price, spice, or ETA filters.";
          await showOtherCities(q || cuisine,city,seq);
          return;
        }
        const dishLabels = res.dishes.map(d => d.restaurant_id + ":" + d.name);
        resultsEl.innerHTML = res.dishes.map((d,i) => renderHomeDishCardHtml(d,
          dishLabels.indexOf(dishLabels[i]) !== dishLabels.lastIndexOf(dishLabels[i]) ? "Menu reference " + d.id : "")).join("");
        wireHomeDishButtons(resultsEl);
      } catch (e) {
        if (e.name === "AbortError") return;
        if (seq !== requestNumber) return;
        resultsEl.innerHTML = `
          <div class="section-state-box">
            <strong>Couldn't load dishes</strong>
            <p>${esc(e.message || "Please try again.")}</p>
            <button class="btn btn-outline btn-sm" id="retry-explore-btn" type="button">Retry</button>
          </div>`;
        $("#retry-explore-btn")?.addEventListener("click", loadExplore);
      }
      return;
    }

    // Restaurants mode
    const params = new URLSearchParams({ city, include_closed: String(!openOnly), limit: "30" });
    if (q) params.set("query", q);
    if (cuisine) params.set("cuisine", cuisine);
    if (minRating) params.set("min_rating", minRating);
    if (maxEta) params.set("max_eta", maxEta);
    if (!state.user && coords.lat != null && coords.lng != null) {
      params.set("lat", String(coords.lat));
      params.set("lng", String(coords.lng));
    }
    try {
      const res = await api(`/api/restaurants?${params.toString()}`);
      if (seq !== requestNumber) return;
      resultsEl.className = "restaurant-grid";
      if (!res.restaurants.length) {
        resultsEl.innerHTML = "";
        emptyEl.classList.remove("hidden");
        emptyEl.querySelector("h3").textContent = "No matching restaurants found";
        emptyEl.querySelector("p").textContent =
          "Try clearing a filter or switching cities to explore more kitchens.";
        return;
      }
      resultsEl.innerHTML = res.restaurants
        .map(
          (r) => `
          <article role="button" tabindex="0" class="rest-card ${r.is_open ? "" : "closed"}" data-rest-id="${esc(r.id)}">
            <div class="rest-card-media">
              <img src="${esc(cuisineImage(r.cuisine))}" alt="${esc(r.cuisine)} food from ${esc(r.name)}" loading="lazy" />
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
                <span class="status-pill ${r.is_open ? "open" : "closed"}">${r.is_open ? "Open" : "Closed"}</span>
                <span>~${r.estimated_eta_minutes} min</span>
                <span>${r.distance_km} km</span>
              </div>
            </div>
          </article>`
        )
        .join("");
      resultsEl.querySelectorAll("[data-rest-id]").forEach((card) =>
        card.addEventListener("click", () => openRestaurantMenu(card.dataset.restId))
      );
    } catch (e) {
        if (e.name === "AbortError") return;
        if (seq !== requestNumber) return;
      resultsEl.innerHTML = `
        <div class="section-state-box">
          <strong>Couldn't load restaurants</strong>
          <p>${esc(e.message || "Please try again.")}</p>
          <button class="btn btn-outline btn-sm" id="retry-explore-rests-btn" type="button">Retry</button>
        </div>`;
      $("#retry-explore-rests-btn")?.addEventListener("click", loadExplore);
    }
  }

  // --- Restaurant Menu Drawer ---

  async function openRestaurantMenu(restaurantId) {
    state.currentMenuRest = restaurantId;
    $("#menu-modal-backdrop").classList.remove("hidden");
    $("#menu-dishes-list").innerHTML = `<p class="muted-sm">Loading menu…</p>`;
    await loadCurrentMenu();
  }

  async function loadCurrentMenu() {
    if (!state.currentMenuRest) return;
    const q = $("#menu-search-input").value.trim();
    const showBlocked = $("#menu-show-restricted").checked;
    const params = new URLSearchParams({ include_restricted: String(showBlocked) });
    if (q) params.set("query", q);

    try {
      const res = await api(`/api/restaurants/${encodeURIComponent(state.currentMenuRest)}/menu?${params.toString()}`);
      const r = res.restaurant;
      const heroImg = $("#menu-hero-img");
      if (heroImg) {
        heroImg.src = cuisineImage(r.cuisine);
        heroImg.alt = `${r.cuisine} dishes at ${r.name}`;
      }
      $("#menu-modal-title").textContent = r.name;
      $("#menu-modal-meta").textContent = `${r.cuisine} · ${r.city} · ★ ${r.rating} · ~${r.estimated_eta_minutes} min ETA · ${
        r.is_open ? "Open now" : "Currently closed"
      }`;

      const notice = $("#menu-security-notice");
      if (r.injection_flagged) {
        notice.classList.remove("hidden");
        notice.textContent =
          "Some promotional text from this listing was hidden for your safety.";
      } else if (!r.is_open) {
        notice.classList.remove("hidden");
        notice.textContent = "This restaurant is currently closed and cannot accept orders.";
      } else {
        notice.classList.add("hidden");
      }

      $("#start-group-from-menu-btn").disabled = !r.is_open;
      const userAlg = new Set(state.user ? state.user.allergens : []);
      const userDiet = state.user ? state.user.diet : null;

      if (!res.dishes.length) {
        $("#menu-dishes-list").innerHTML = `<p class="muted-sm">No matching safe dishes on this menu.</p>`;
        return;
      }

      const cartQtyMap = new Map(
        (state.cart?.items || []).map((it) => [it.dish_id, it.quantity])
      );
      const grouped = new Map();
      res.dishes.forEach((d) => {
        const cat = d.category || r.cuisine || "Menu";
        if (!grouped.has(cat)) grouped.set(cat, []);
        grouped.get(cat).push(d);
      });
      const names = new Map();
      for (const d of res.dishes) names.set(d.name, (names.get(d.name) || 0) + 1);
      const showCatHeaders = grouped.size > 1;

      const renderDishRow = (d) => {
        dishCache.set(String(d.id),{...d,restaurant_id:r.id,restaurant_name:r.name,restaurant_cuisine:r.cuisine,distance_km:r.distance_km});
        const algConflict = d.allergens.filter((a) => userAlg.has(a));
        let dietBlocked = false;
        if (userDiet === "jain") dietBlocked = !(d.veg_type === "veg" && d.jain_friendly);
        if (userDiet === "veg") dietBlocked = d.veg_type !== "veg";
        if (userDiet === "eggetarian") dietBlocked = !["veg", "egg"].includes(d.veg_type);
        const blocked = !r.is_open || algConflict.length > 0 || dietBlocked;
        const reason = !r.is_open
          ? "Restaurant closed"
          : algConflict.length
          ? `Contains ${algConflict.join(", ")}`
          : dietBlocked
          ? `Outside ${userDiet} diet`
          : "";
        const inCartQty = cartQtyMap.get(d.id) || 0;

        const actionHtml = blocked
          ? `<button class="btn btn-outline btn-sm" disabled>Locked</button>`
          : inCartQty > 0
          ? `<div class="qty-stepper menu-qty-stepper">
               <button type="button" data-menu-qty-dish="${esc(d.id)}" data-menu-qty-val="${inCartQty - 1}" aria-label="Decrease quantity">−</button>
               <span>${inCartQty}</span>
               <button type="button" data-menu-qty-dish="${esc(d.id)}" data-menu-qty-val="${inCartQty + 1}" aria-label="Increase quantity">+</button>
             </div>`
          : `<button class="btn btn-primary btn-sm" data-add-dish="${esc(d.id)}">+ Add</button>`;

        return `
          <div class="menu-item-row ${blocked ? "blocked" : ""}">
            <div>
              <div class="tag-row" style="margin-bottom:4px">
                ${dietBadge(d.veg_type, d.jain_friendly)}
                <span class="badge">${spiceLabel(d.spice_level)} (${d.spice_level}/5)</span>
                <span class="badge">${d.eta_minutes}m ETA</span>
                ${d.allergens.map((a) => `<span class="badge allergen">${esc(a)}</span>`).join("")}
              </div>
              <button type="button" class="dish-link" data-view-dish="${esc(d.id)}">${esc(d.name)}</button> ${names.get(d.name) > 1 ? esc(d.id) : ""}
              <div class="muted-sm">★ ${d.rating} · ${formatINR(d.price)} ${reason ? `· <em>${esc(reason)}</em>` : ""}</div>
            </div>
            ${actionHtml}
          </div>`;
      };

      const sectionsHtml = Array.from(grouped.entries())
        .map(([cat, list]) => {
          const head = showCatHeaders
            ? `<div class="menu-cat-heading">${esc(cat)} <span class="muted-sm">(${list.length})</span></div>`
            : "";
          return `${head}${list.map(renderDishRow).join("")}`;
        })
        .join("");

      $("#menu-dishes-list").innerHTML = sectionsHtml;

      $("#menu-dishes-list")
        .querySelectorAll("[data-add-dish]:not(:disabled)")
        .forEach((btn) =>
          btn.addEventListener("click", async () => {
            await addToCart(btn.dataset.addDish, 1);
            loadCurrentMenu();
          })
        );
      $("#menu-dishes-list")
        .querySelectorAll("[data-menu-qty-dish]")
        .forEach((btn) =>
          btn.addEventListener("click", async () => {
            await updateCartQty(btn.dataset.menuQtyDish, Number(btn.dataset.menuQtyVal));
            loadCurrentMenu();
          })
        );
    } catch (e) {
      $("#menu-dishes-list").innerHTML = `<p class="muted-sm">${esc(e.message)}</p>`;
    }
  }

