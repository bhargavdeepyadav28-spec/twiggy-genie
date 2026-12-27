// Twiggy Genie: search. Shares global scope; load order is set in index.html.
  // --- Hero Search, Recent Searches & Autocomplete ---

  function getRecentSearches() {
    try {
      const raw = JSON.parse(sessionStorage.getItem("twiggy_recent_searches") || "[]");
      return Array.isArray(raw) ? raw.filter(Boolean).slice(0, 6) : [];
    } catch {
      return [];
    }
  }

  function recordRecentSearch(term) {
    const clean = (term || "").trim();
    if (!clean || clean.length < 2) return;
    const prev = getRecentSearches().filter((t) => t.toLowerCase() !== clean.toLowerCase());
    sessionStorage.setItem("twiggy_recent_searches", JSON.stringify([clean, ...prev].slice(0, 6)));
  }

  function showEmptySearchSuggestions() {
    const dd = $("#hero-suggest-dropdown");
    if (!dd) return;
    const recent = getRecentSearches();
    const popular = ["Biryani", "Andhra Meals", "Dosa", "Pizzas", "Momos", "Telangana Specials", "Chaat", "Desserts"];
    dd.innerHTML = `
      ${
        recent.length
          ? `<div class="suggest-group">
              <div class="suggest-group-head-row">
                <span class="suggest-group-label">Recent searches</span>
                <button type="button" class="link-btn-tiny" id="clear-recent-searches-btn">Clear</button>
              </div>
              <div class="suggest-chips-wrap">
                ${recent.map((r) => `<button type="button" class="suggest-chip" data-recent-q="${esc(r)}">${esc(r)}</button>`).join("")}
              </div>
            </div>`
          : ""
      }
      <div class="suggest-group">
        <span class="suggest-group-label">Popular categories</span>
        <div class="suggest-chips-wrap">
          ${popular.map((p) => `<button type="button" class="suggest-chip popular" data-pop-cat="${esc(p)}">${esc(p)}</button>`).join("")}
        </div>
      </div>`;
    dd.classList.remove("hidden");
    dd.querySelector("#clear-recent-searches-btn")?.addEventListener("click", (e) => {
      e.stopPropagation();
      localStorage.removeItem("twiggy_recent_searches");
      sessionStorage.removeItem("twiggy_recent_searches");
      showEmptySearchSuggestions();
    });
    dd.querySelectorAll("[data-recent-q]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const q = btn.dataset.recentQ;
        if ($("#hero-search-input")) $("#hero-search-input").value = q;
        submitHeroSearch(q);
      })
    );
    dd.querySelectorAll("[data-pop-cat]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const cat = btn.dataset.popCat;
        recordRecentSearch(cat);
        closeHeroSuggest();
        resetFilterState();
        if (isDishCategory(cat)) {
          setExploreMode("dishes");
          if ($("#explore-query")) $("#explore-query").value = cat;
        } else {
          setExploreMode("restaurants");
          state.filters.cuisine = cat;
          if ($("#explore-query")) $("#explore-query").value = "";
        }
        switchView("explore");
      })
    );
  }

  function closeHeroSuggest() {
    const dd = $("#hero-suggest-dropdown");
    if (dd) dd.classList.add("hidden");
  }

  async function fetchHeroSuggestions(rawQuery) {
    const dd = $("#hero-suggest-dropdown");
    if (!dd) return;
    const q = (rawQuery || "").trim();
    if (!q) {
      showEmptySearchSuggestions();
      return;
    }
    const city = currentActiveCity();
    const coords = currentGuestCoords();
    const seq = ++state.heroSuggestSeq;
    dd.classList.remove("hidden");
    dd.innerHTML = `<div class="suggest-empty">Searching in ${esc(city)}…</div>`;

    try {
      const sugParams = new URLSearchParams({ q, city, limit: "5" });
      if (!state.user && coords.lat != null && coords.lng != null) {
        sugParams.set("lat", String(coords.lat));
        sugParams.set("lng", String(coords.lng));
      }
      const res = await api(`/api/search/suggest?${sugParams.toString()}`);
      if (seq !== state.heroSuggestSeq) return;
      const cuisines = res.cuisines || [];
      const restaurants = res.restaurants || [];
      const dishes = res.dishes || [];
      if (!cuisines.length && !restaurants.length && !dishes.length) {
        dd.innerHTML = `<div class="suggest-empty">No matching dishes, restaurants, or cuisines in ${esc(res.city || city)}.</div>`;
        return;
      }

      const parts = [];
      if (cuisines.length) {
        parts.push(`<div class="suggest-group-label">Cuisines</div>`);
        cuisines.forEach((c) => {
          parts.push(`
            <button type="button" class="suggest-item" data-suggest-type="cuisine" data-suggest-value="${esc(c)}">
              <span class="suggest-item-main"><strong>${esc(c)}</strong><span class="suggest-item-meta">Cuisine in ${esc(res.city || city)}</span></span>
              <span class="suggest-item-right">Filter →</span>
            </button>`);
        });
      }
      if (restaurants.length) {
        parts.push(`<div class="suggest-group-label">Restaurants</div>`);
        restaurants.forEach((r) => {
          parts.push(`
            <button type="button" class="suggest-item" data-suggest-type="restaurant" data-suggest-value="${esc(r.id)}">
              <span class="suggest-item-main"><strong>${esc(r.name)}</strong><span class="suggest-item-meta">${esc(r.cuisine)} · ★ ${r.rating} · ~${r.eta_minutes} min</span></span>
              <span class="suggest-item-right">Menu →</span>
            </button>`);
        });
      }
      if (dishes.length) {
        parts.push(`<div class="suggest-group-label">Dishes</div>`);
        dishes.forEach((d) => {
          parts.push(`
            <button type="button" class="suggest-item" data-suggest-type="dish" data-suggest-value="${esc(d.id)}">
              <span class="suggest-item-main"><strong>${esc(d.name)}</strong><span class="suggest-item-meta">${esc(d.restaurant_name)} · ${esc(d.cuisine)} · ~${d.eta_minutes} min</span></span>
              <span class="suggest-item-right">${formatINR(d.price)}</span>
            </button>`);
        });
      }
      dd.innerHTML = parts.join("");
      dd.querySelectorAll("[data-suggest-type]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const type = btn.dataset.suggestType;
          const val = btn.dataset.suggestValue;
          closeHeroSuggest();
          if (type === "cuisine" && !isDishCategory(val)) {
            setExploreMode("restaurants");
            resetFilterState();
            state.filters.cuisine = val;
            $("#explore-query").value = "";
            switchView("explore");
          } else if (type === "restaurant") {
            openRestaurantMenu(val);
          } else if(type==="dish"){
            const dish=dishes.find(d=>d.id===val);
            if(dish)openDishDetail(dish);
          } else if (type==="cuisine") {
            setExploreMode("dishes");
            resetFilterState();
            $("#explore-query").value = val;
            switchView("explore");
          }
        });
      });
    } catch (err) {
      if (err.name === "AbortError") return;
      if (seq !== state.heroSuggestSeq) return;
      dd.innerHTML = `<div class="suggest-empty">${esc(err.message || "Could not load suggestions.")}</div>`;
    }
  }

  function submitHeroSearch(eventOrQuery) {
    let q = "";
    if (typeof eventOrQuery === "string") {
      q = eventOrQuery.trim();
    } else {
      if (eventOrQuery && typeof eventOrQuery.preventDefault === "function") {
        eventOrQuery.preventDefault();
      }
      q = ($("#hero-search-input")?.value || "").trim();
    }
    if (q) recordRecentSearch(q);
    closeHeroSuggest();
    resetFilterState();
    $("#explore-query").value = q;
    setExploreMode(q ? "dishes" : "restaurants");
    switchView("explore");
  }

  // --- Explore Filters Drawer & Active Chips ---

  function resetFilterState() {
    state.filters = {
      cuisine: "",
      diet: "",
      maxPrice: "",
      minRating: "",
      spice: "",
      maxEta: "",
      openOnly: true,
    };
  }

  function syncFiltersUiFromState() {
    const f = state.filters;
    if ($("#filter-cuisine")) $("#filter-cuisine").value = f.cuisine || "";
    if ($("#filter-diet")) $("#filter-diet").value = f.diet || "";
    if ($("#filter-max-price")) $("#filter-max-price").value = f.maxPrice || "";
    if ($("#filter-min-rating")) $("#filter-min-rating").value = f.minRating || "";
    if ($("#filter-spice")) $("#filter-spice").value = f.spice || "";
    if ($("#filter-max-eta")) $("#filter-max-eta").value = f.maxEta || "";
    if ($("#filter-open-only")) $("#filter-open-only").checked = f.openOnly !== false;
    updateFilterCountBadge();
    renderActiveFilterChips();
  }

  function getActiveFilterEntries() {
    const f = state.filters;
    const entries = [];
    if (f.cuisine) entries.push({ key: "cuisine", label: f.cuisine });
    if (f.diet) entries.push({ key: "diet", label: `Diet: ${f.diet}` });
    if (f.maxPrice) entries.push({ key: "maxPrice", label: `Under ₹${f.maxPrice}` });
    if (f.minRating) entries.push({ key: "minRating", label: `${f.minRating}★+` });
    if (f.spice) entries.push({ key: "spice", label: `Spice: ${f.spice}` });
    if (f.maxEta) entries.push({ key: "maxEta", label: `≤ ${f.maxEta} min` });
    if (f.openOnly === false) entries.push({ key: "openOnly", label: "Include closed" });
    return entries;
  }

  function updateFilterCountBadge() {
    const count = getActiveFilterEntries().length;
    const badge = $("#filter-count-badge");
    if (!badge) return;
    badge.textContent = String(count);
    badge.classList.toggle("hidden", count === 0);
  }

  function renderActiveFilterChips() {
    const row = $("#active-filter-chips");
    if (!row) return;
    const entries = getActiveFilterEntries();
    if (!entries.length) {
      row.innerHTML = "";
      row.classList.add("hidden");
      return;
    }
    row.classList.remove("hidden");
    row.innerHTML =
      entries
        .map(
          (item) => `
          <span class="filter-chip">
            <span>${esc(item.label)}</span>
            <button type="button" class="filter-chip-remove" data-remove-filter="${esc(item.key)}" aria-label="Remove filter ${esc(item.label)}">×</button>
          </span>`
        )
        .join("") +
      `<button type="button" class="link-btn" id="inline-clear-filters-btn" style="font-size:0.8rem">Clear all</button>`;

    row.querySelectorAll("[data-remove-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.removeFilter;
        state.filters[key] = key === "openOnly" ? true : "";
        syncFiltersUiFromState();
        loadExplore();
      });
    });
    $("#inline-clear-filters-btn")?.addEventListener("click", clearAllFilters);
  }

  function openFiltersDrawer() {
    syncFiltersUiFromState();
    const note = $("#filters-safety-note");
    if (note) {
      note.textContent = state.user
        ? `Safety guarantee: your ${state.user.diet} diet and ${
            state.user.allergens.length ? `${state.user.allergens.join(", ")} allergen lock(s)` : "profile settings"
          } cannot be bypassed by filter selections.`
        : "Safety guarantee: sign in to activate strict dietary and allergen locks across all searches.";
    }
    $("#filters-drawer-backdrop")?.classList.remove("hidden");
  }

  function closeFiltersDrawer() {
    $("#filters-drawer-backdrop")?.classList.add("hidden");
  }

  function applyFiltersFromDrawer() {
    state.filters = {
      cuisine: $("#filter-cuisine")?.value || "",
      diet: $("#filter-diet")?.value || "",
      maxPrice: $("#filter-max-price")?.value || "",
      minRating: $("#filter-min-rating")?.value || "",
      spice: $("#filter-spice")?.value || "",
      maxEta: $("#filter-max-eta")?.value || "",
      openOnly: $("#filter-open-only") ? $("#filter-open-only").checked : true,
    };
    updateFilterCountBadge();
    renderActiveFilterChips();
    closeFiltersDrawer();
    loadExplore();
  }

  function clearAllFilters() {
    if ($("#explore-query")) $("#explore-query").value = "";
    resetFilterState();
    syncFiltersUiFromState();
    closeFiltersDrawer();
    loadExplore();
  }

