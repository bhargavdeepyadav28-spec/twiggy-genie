// Twiggy Genie: auth. Shares global scope; load order is set in index.html.
  // --- Init & Auth ---

  const CUISINE_IMAGES = {
    "Andhra": "/assets/andhra_meals.webp",
    "Andhra Meals": "/assets/andhra_meals.webp",
    "Bakery & Cakes": imageForCategory("Bakery & Cakes"),
    "Biryani": "/assets/biryani.webp",
    "Breakfast & Tiffins": "/assets/south_indian.webp",
    "Burgers": "/assets/burger.webp",
    "Chaat": "/assets/chaat.webp",
    "Chinese": "/assets/chinese.webp",
    "Curries & Gravies": "/assets/curries.webp",
    "Desserts": "/assets/desserts.webp",
    "Dosa": "/assets/dosa.webp",
    "Fried Rice": imageForCategory("Fried Rice"),
    "Healthy": "/assets/healthy.webp",
    "Ice Cream": imageForCategory("Ice Cream"),
    "Idli": "/assets/idli.webp",
    "Juices & Shakes": imageForCategory("Juices & Shakes"),
    "Momos": "/assets/momos.webp",
    "Noodles": "/assets/noodles.webp",
    "North Indian": "/assets/north_indian.webp",
    "Parotta & Flatbreads": "/assets/parotta.webp",
    "Pizzas": "/assets/pizza.webp",
    "Rolls & Wraps": "/assets/rolls.webp",
    "Salads & Bowls": "/assets/healthy.webp",
    "Seafood": "/assets/seafood.webp",
    "South Indian": "/assets/south_indian.webp",
    "Street Food": "/assets/street_food.webp",
    "Tandoor & Kebabs": "/assets/kebabs.webp",
    "Tea & Coffee": imageForCategory("Tea & Coffee"),
    "Telangana": "/assets/telangana_specials.webp",
    "Telangana Specials": "/assets/telangana_specials.webp",
  };

  // 28 food categories (21 bespoke generated food photos + 7 shared curated feast photos)
  const CATEGORY_CAROUSEL_ITEMS = [
    { label: "Biryani", img: "/assets/biryani.webp", kind: "dish", value: "Biryani" },
    { label: "Andhra Meals", img: "/assets/andhra_meals.webp", kind: "cuisine", value: "Andhra Meals" },
    { label: "Telangana Specials", img: "/assets/telangana_specials.webp", kind: "cuisine", value: "Telangana Specials" },
    { label: "South Indian", img: "/assets/south_indian.webp", kind: "cuisine", value: "South Indian" },
    { label: "Dosa", img: "/assets/dosa.webp", kind: "dish", value: "Dosa" },
    { label: "Idli", img: "/assets/idli.webp", kind: "dish", value: "Idli" },
    { label: "Breakfast & Tiffins", img: "/assets/south_indian.webp", kind: "cuisine", value: "Breakfast & Tiffins", pos: "25% 35%" },
    { label: "Pizzas", img: "/assets/pizza.webp", kind: "cuisine", value: "Pizzas" },
    { label: "Burgers", img: "/assets/burger.webp", kind: "cuisine", value: "Burgers" },
    { label: "Rolls & Wraps", img: "/assets/rolls.webp", kind: "cuisine", value: "Rolls & Wraps" },
    { label: "Momos", img: "/assets/momos.webp", kind: "cuisine", value: "Momos" },
    { label: "North Indian", img: "/assets/north_indian.webp", kind: "cuisine", value: "North Indian" },
    { label: "Tandoor & Kebabs", img: "/assets/kebabs.webp", kind: "cuisine", value: "Tandoor & Kebabs" },
    { label: "Curries & Gravies", img: "/assets/curries.webp", kind: "cuisine", value: "Curries & Gravies" },
    { label: "Parotta & Flatbreads", img: "/assets/parotta.webp", kind: "cuisine", value: "Parotta & Flatbreads" },
    { label: "Chaat", img: "/assets/chaat.webp", kind: "cuisine", value: "Chaat" },
    { label: "Street Food", img: "/assets/street_food.webp", kind: "cuisine", value: "Street Food" },
    { label: "Chinese", img: "/assets/chinese.webp", kind: "cuisine", value: "Chinese" },
    { label: "Noodles", img: "/assets/noodles.webp", kind: "cuisine", value: "Noodles" },
    { label: "Fried Rice", img: imageForCategory("Fried Rice"), kind: "cuisine", value: "Fried Rice", pos: "72% 60%" },
    { label: "Seafood", img: "/assets/seafood.webp", kind: "cuisine", value: "Seafood" },
    { label: "Desserts", img: "/assets/desserts.webp", kind: "cuisine", value: "Desserts" },
    { label: "Bakery & Cakes", img: imageForCategory("Bakery & Cakes"), kind: "cuisine", value: "Bakery & Cakes", pos: "22% 40%" },
    { label: "Ice Cream", img: imageForCategory("Ice Cream"), kind: "cuisine", value: "Ice Cream", pos: "75% 32%" },
    { label: "Juices & Shakes", img: imageForCategory("Juices & Shakes"), kind: "cuisine", value: "Juices & Shakes", pos: "78% 28%" },
    { label: "Tea & Coffee", img: imageForCategory("Tea & Coffee"), kind: "cuisine", value: "Tea & Coffee", pos: "82% 24%" },
    { label: "Healthy", img: "/assets/healthy.webp", kind: "cuisine", value: "Healthy" },
    { label: "Salads & Bowls", img: "/assets/healthy.webp", kind: "cuisine", value: "Salads & Bowls", pos: "28% 58%" },
  ];

  function isDishCategory(value) {
    return CATEGORY_CAROUSEL_ITEMS.some(item => item.label.toLowerCase() === String(value).toLowerCase());
  }

  function imageForCategory(label) {
    if(label==="Juices & Shakes")return "/assets/drink.svg";
    return ({"Tea & Coffee":"/assets/coffee.svg","Ice Cream":"/assets/sundae.svg",
      "Bakery & Cakes":"/assets/cake.svg","Fried Rice":"/assets/rice.svg"})[label] || null;
  }

  function cuisineImage(cuisine) {
    if (imageForCategory(cuisine)) return imageForCategory(cuisine);
    return CUISINE_IMAGES[cuisine] || "/assets/hero.webp";
  }

  function dishImage(name, cuisine, category) {
    if (/\bsamosa matar chaat\b/i.test(name)) return "/assets/chaat.webp";
    if (/\bkadai subz kolhapuri\b/i.test(name)) return "/assets/curries.webp";
    // The biryani photo shows meat, so vegetarian biryanis get a labelled tile instead.
    if (/biryani/i.test(name) && /\b(veg|vegetable|paneer|mushroom|jain|soya)\b/i.test(name)) return "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 160"><rect width="240" height="160" fill="#ffecd5"/><text x="120" y="86" text-anchor="middle" font-family="sans-serif" font-size="18" font-weight="700" fill="#8a3200">Vegetarian biryani</text></svg>');
    if (/\b(juice|smoothie|lassi|milkshake|lemonade|mojito)\b/i.test(name)) return "/assets/drink.svg";
    if (/\b(puri|poori) bhaji/i.test(name)) return "/assets/puri.svg";
    if (imageForCategory(category)) return imageForCategory(category);
    if (/biryani/i.test(name)) return "/assets/biryani.webp";
    const low = String(name || "").toLowerCase();
    if (/salad/.test(low)) return "/assets/healthy.webp";
    if (/prawn|crab|fish|calamari|chepala/.test(low)) return "/assets/seafood.webp";
    if (/dosa/.test(low)) return "/assets/dosa.webp";
    if (/pizza/.test(low)) return "/assets/pizza.webp";
    if (category && CUISINE_IMAGES[category]) return CUISINE_IMAGES[category];
    if (low.includes("pizza")) return "/assets/pizza.webp";
    if (low.includes("burger")) return "/assets/burger.webp";
    if (low.includes("momo")) return "/assets/momos.webp";
    if (low.includes("roll") || low.includes("wrap")) return "/assets/rolls.webp";
    if (low.includes("kebab") || low.includes("tikka")) return "/assets/kebabs.webp";
    if (low.includes("chaat") || low.includes("puri")) return "/assets/chaat.webp";
    if (low.includes("parotta") || low.includes("paratha")) return "/assets/parotta.webp";
    if (low.includes("noodle") || low.includes("chowmein")) return "/assets/noodles.webp";
    if (low.includes("gongura") || low.includes("avakaya") || low.includes("pesarattu") || low.includes("pulusu")) return "/assets/andhra_meals.webp";
    if (low.includes("sarvapindi") || low.includes("sakinalu") || low.includes("bagara") || low.includes("kollapur")) return "/assets/telangana_specials.webp";
    if (low.includes("idli")) return "/assets/idli.webp";
    if (low.includes("dosa")) return "/assets/dosa.webp";
    if (low.includes("masala") || low.includes("curry") || low.includes("kura")) return "/assets/curries.webp";
    return CUISINE_IMAGES[category] || cuisineImage(cuisine);
  }

  function setExploreMode(mode) {
    state.exploreMode = mode === "dishes" ? "dishes" : "restaurants";
    const open = $("#filter-open-only");
    if (open) {
      open.disabled = state.exploreMode === "dishes";
      if (open.disabled) open.checked = true;
      open.title = open.disabled ? "Dish search only shows open kitchens" : "";
    }
    $("#tab-restaurants")?.classList.toggle("active", state.exploreMode === "restaurants");
    $("#tab-dishes")?.classList.toggle("active", state.exploreMode === "dishes");
  }

  function updateCarouselArrows() {
    const box = $("#home-cuisine-gallery");
    const prev = $("#cat-scroll-prev");
    const next = $("#cat-scroll-next");
    if (!box || !prev || !next) return;
    prev.disabled = box.scrollLeft <= 4;
    next.disabled = box.scrollLeft + box.clientWidth >= box.scrollWidth - 4;
  }

  function renderHomeCuisineGallery() {
    const box = $("#home-cuisine-gallery");
    if (!box) return;
    box.innerHTML = CATEGORY_CAROUSEL_ITEMS
      .map(
        (item, idx) => `
        <button class="cat-photo-card" type="button" data-cat-idx="${idx}" aria-label="Explore ${esc(item.label)}">
          <span class="cat-photo-ring">
            <img src="${esc(imageForCategory(item.label) || item.img)}" alt="${esc(item.label)}" loading="lazy"${item.pos ? ` style="object-position:${esc(item.pos)}"` : ""} />
          </span>
          <span class="cat-photo-label">${esc(item.label)}</span>
        </button>`
      )
      .join("");
    box.querySelectorAll("[data-cat-idx]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const picked = CATEGORY_CAROUSEL_ITEMS[Number(btn.dataset.catIdx)];
        if (!picked) return;
        resetFilterState();
        if (isDishCategory(picked.label)) {
          setExploreMode("dishes");
          if ($("#explore-query")) $("#explore-query").value = picked.label;
        } else {
          setExploreMode("restaurants");
          state.filters.cuisine = picked.value;
          if ($("#explore-query")) $("#explore-query").value = "";
        }
        switchView("explore");
      })
    );
    box.addEventListener("scroll", updateCarouselArrows, { passive: true });
    requestAnimationFrame(updateCarouselArrows);
  }

  async function bootstrap() {
    try { renderHomeCuisineGallery(); } catch (e) { console.error("renderHomeCuisineGallery failed:", e); }
    try { renderHomeCuisinePills(); } catch (e) { console.error("renderHomeCuisinePills failed:", e); }
    try { showHomeSkeletons(); } catch (e) { console.error("showHomeSkeletons failed:", e); }
    try { bindEvents(); } catch (e) { console.error("bindEvents failed:", e); }
    try { renderDeveloperPage(); } catch (e) { console.error("renderDeveloperPage failed:", e); }

    try {
      const meta = await api("/api/meta");
      state.meta = meta;
      try { populateSelects(); } catch (e) { console.error("populateSelects failed:", e); }
      try { renderHomeCuisinePills(); } catch (e) { console.error("renderHomeCuisinePills failed:", e); }
      updateLlmModeBadge(false);
      if(meta.gemini_configured && $("#llm-mode-badge")) $("#llm-mode-badge").textContent = "Gemini configured";
    } catch (e) {
      console.error("Failed loading meta:", e);
    }

    if (state.token) {
      try {
        const res = await api("/api/auth/me");
        state.user = res.user;
      } catch {
        state.token = null;
        sessionStorage.removeItem("twiggy_token");
      }
    }

    try { updateAuthUI(); } catch (e) { console.error("updateAuthUI failed:", e); }
    try { syncFiltersUiFromState(); } catch (e) { console.error("syncFiltersUiFromState failed:", e); }
    try {
      if (state.user) {
        await refreshCart();
      }
    } catch (e) {
      console.error("refreshCart failed:", e);
    }
    try {
      await loadRecommendations();
    } catch (e) {
      console.error("loadRecommendations failed:", e);
    }

    window.addEventListener("popstate", restoreLocation);
    if (location.hash) restoreLocation();
    // Handle shareable group order URL ?group=CODE
    const params = new URLSearchParams(window.location.search);
    const groupCode = params.get("group");
    if (groupCode) {
      openGroupOrder(groupCode);
    }
  }

  function updateLlmModeBadge(geminiLive, errorCode = null) {
    const b = $("#llm-mode-badge");
    if (!b) return;
    b.classList.remove("live", "warn");
    if (errorCode === "API_KEY_INVALID") {
      b.textContent = "Smart Assistant · Offline Key";
      b.classList.add("warn");
    } else if (errorCode) {
      b.textContent = `Smart Assistant (${errorCode})`;
      b.classList.add("warn");
    } else if (geminiLive) {
      b.textContent = "Gemini AI · Live";
      b.classList.add("live");
    } else {
      b.textContent = "Smart Assistant · Ready";
    }
  }

  function populateSelects() {
    const cityOptions = state.meta.cities
      .map((c) => `<option value="${esc(c)}">${esc(c)}</option>`)
      .join("");
    ["#reg-city", "#addr-city"].forEach((sel) => {
      const el = $(sel);
      if (el) el.innerHTML = cityOptions;
    });

    const cuisineEl = $("#filter-cuisine");
    if (cuisineEl) {
      const merged = Array.from(
        new Set([...(state.meta.cuisines || []), ...(state.meta.categories || [])])
      ).sort((a, b) => a.localeCompare(b));
      cuisineEl.innerHTML =
        `<option value="">All cuisines &amp; categories</option>` +
        merged.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    }

    const allergens = state.meta.allergens.length
      ? state.meta.allergens
      : ["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"];
    const algHtml = (prefix) =>
      allergens
        .map(
          (a) =>
            `<label class="checkbox-pill"><input type="checkbox" name="${prefix}-allergen" value="${esc(a)}" /><span>${esc(a.replace("_", " "))}</span></label>`
        )
        .join("");
    $("#reg-allergens-grid").innerHTML = algHtml("reg");
    $("#prof-allergens-grid").innerHTML = algHtml("prof");
  }

  function currentActiveCity() {
    const cities = state.meta?.cities?.length ? state.meta.cities : KNOWN_CITIES;
    if (state.user && state.user.city) return sanitizeCity(state.user.city, cities);
    return sanitizeCity(localStorage.getItem("twiggy_city") || state.selectedCity, cities);
  }

  function currentGuestCoords() {
    if (state.user) return { lat: state.user.lat, lng: state.user.lng };
    if (Number.isFinite(state.selectedLat) && Number.isFinite(state.selectedLng)) {
      return { lat: state.selectedLat, lng: state.selectedLng };
    }
    return { lat: null, lng: null };
  }

  function currentGuestAreaLabel(city) {
    if (state.user && state.user.address) {
      const part = state.user.address.split(",")[0]?.trim();
      if (part && part.length <= 28 && !part.toLowerCase().includes(city.toLowerCase())) {
        return `${part} · Change`;
      }
      return "Change location";
    }
    if (state.selectedArea && state.selectedArea.toLowerCase() !== "city center") {
      return `${state.selectedArea} · Change`;
    }
    return "Change location";
  }

  function syncCityLabels(city) {
    const label = city || "Bengaluru";
    state.selectedCity = label;
    if ($("#header-city-label")) $("#header-city-label").textContent = label;
    if ($("#header-area-sub")) {
      const area = state.user && state.user.address
        ? state.user.address.split(",")[0]?.trim()
        : (state.selectedArea && state.selectedArea.toLowerCase() !== "city center" ? state.selectedArea : "");
      $("#header-area-sub").textContent = area && !area.toLowerCase().includes(label.toLowerCase()) ? area : "Select area";
    }
    if ($("#mobile-city-label")) $("#mobile-city-label").textContent = label;
    if ($("#explore-city-label")) $("#explore-city-label").textContent = label;
    if ($("#hero-city-label")) $("#hero-city-label").textContent = label;
    if ($("#hero-area-label")) $("#hero-area-label").textContent = currentGuestAreaLabel(label);
    if ($("#home-top-rests-title")) $("#home-top-rests-title").textContent = `Top-rated restaurants in ${label}`;
    if ($("#prof-city-display")) $("#prof-city-display").textContent = label;
    if ($("#addr-city") && !$("#addr-city").matches(":focus")) {
      $("#addr-city").value = label;
    }
    if ($("#prof-active-address-display")) {
      $("#prof-active-address-display").textContent = state.user
        ? state.user.address
        : `Sign in to save a verified address in ${label}`;
    }
  }

  function applyVoiceSettingsToGenieUI() {
    const micBtn = $("#voice-mic-btn");
    if (micBtn) {
      micBtn.classList.toggle("hidden", !state.voiceEnabled);
    }
    const ttsLabel = $("#tts-label");
    if (ttsLabel) {
      ttsLabel.textContent = `Voice reply: ${state.ttsEnabled ? "On" : "Off"}`;
    }
  }

  function updateAuthUI() {
    closeProfileDropdown();
    if (state.user) {
      const firstName = (state.user.name || "there").trim().split(/\s+/)[0];
      $("#auth-header-btns")?.classList.add("hidden");
      $("#mobile-auth-row")?.classList.add("hidden");
      $("#hero-guest-cta")?.classList.add("hidden");
      $("#profile-dropdown-wrap")?.classList.remove("hidden");
      $("#mobile-logout-btn")?.classList.remove("hidden");
      $("#logout-btn")?.classList.remove("hidden");
      $("#user-name-label").textContent = firstName;
      $("#user-avatar").textContent = (firstName[0] || "U").toUpperCase();
      if ($("#dropdown-user-fullname")) $("#dropdown-user-fullname").textContent = state.user.name;
      if ($("#dropdown-user-email")) $("#dropdown-user-email").textContent = state.user.email;
      if ($("#home-craving-heading")) $("#home-craving-heading").textContent = `What are you craving, ${firstName}?`;
      state.voiceEnabled = state.user.voice_enabled !== undefined ? Boolean(state.user.voice_enabled) : true;
      state.ttsEnabled = Boolean(state.user.voice_tts);
      state.voiceLang = state.user.voice_lang || "en-IN";
      state.selectedAddress = state.user.address || "";
      state.selectedLat = state.user.lat;
      state.selectedLng = state.user.lng;
      localStorage.setItem("twiggy_city", state.user.city);
      sessionStorage.setItem("twiggy_address", state.user.address || "");
      if (state.user.lat != null) sessionStorage.setItem("twiggy_lat", String(state.user.lat));
      if (state.user.lng != null) sessionStorage.setItem("twiggy_lng", String(state.user.lng));
      syncCityLabels(state.user.city);
      renderGenieSafetyTags();
      applyVoiceSettingsToGenieUI();
    } else {
      $("#auth-header-btns")?.classList.remove("hidden");
      $("#mobile-auth-row")?.classList.remove("hidden");
      $("#hero-guest-cta")?.classList.remove("hidden");
      $("#profile-dropdown-wrap")?.classList.add("hidden");
      $("#mobile-logout-btn")?.classList.add("hidden");
      $("#logout-btn")?.classList.add("hidden");
      if ($("#home-craving-heading")) $("#home-craving-heading").textContent = "What are you craving today?";
      state.voiceEnabled = true;
      state.voiceLang = "en-IN";
      syncCityLabels(currentActiveCity());
      $("#cart-badge").textContent = "0";
      state.cart = null;
      renderGenieSafetyTags();
      applyVoiceSettingsToGenieUI();
    }
  }

  function renderGenieSafetyTags() {
    const box = $("#genie-safety-tags");
    if (!box) return;
    if (!state.user) {
      box.innerHTML = `<span class="badge">Sign in to activate profile locks</span>`;
      return;
    }
    const tags = [
      `<span class="badge veg">${esc(state.user.diet)}</span>`,
      `<span class="badge">${esc(state.user.city)}</span>`,
      `<span class="badge accent">₹${Math.round(state.user.default_budget)} default</span>`,
    ];
    if (state.user.language && state.user.language !== "en") {
      tags.push(`<span class="badge">${esc(state.user.language)}</span>`);
    }
    state.user.allergens.forEach((a) => {
      tags.push(`<span class="badge allergen">No ${esc(a.replace("_", " "))}</span>`);
    });
    box.innerHTML = tags.join("");
  }

  function showAuthError(msg = "") {
    const el = $("#auth-error-banner");
    if (!el) return;
    if (!msg) {
      el.textContent = "";
      el.classList.add("hidden");
      return;
    }
    el.textContent = msg;
    el.classList.remove("hidden");
  }

  function openAuthModal(tab = "login") {
    $("#mobile-nav")?.classList.add("hidden");
    showAuthError("");
    if (tab === "register") {
      if ($("#reg-city")) $("#reg-city").value = currentActiveCity();
      if ($("#reg-address") && !$("#reg-address").value.trim() && state.selectedAddress) {
        $("#reg-address").value = state.selectedAddress;
      }
    }
    $("#auth-modal-backdrop").classList.remove("hidden");
    switchAuthTab(tab);
  }

  function closeAuthModal() {
    $("#auth-modal-backdrop").classList.add("hidden");
    showAuthError("");
  }

  function switchAuthTab(tab) {
    const isLogin = tab === "login";
    showAuthError("");
    $("#auth-tab-login").classList.toggle("active", isLogin);
    $("#auth-tab-login").setAttribute("aria-selected", String(isLogin));
    $("#auth-tab-register").classList.toggle("active", !isLogin);
    $("#auth-tab-register").setAttribute("aria-selected", String(!isLogin));
    $("#login-form").classList.toggle("hidden", !isLogin);
    $("#register-form").classList.toggle("hidden", isLogin);
    if ($("#auth-modal-title")) {
      $("#auth-modal-title").textContent = isLogin ? "Welcome back" : "Create your account";
    }
    if ($("#auth-modal-sub")) {
      $("#auth-modal-sub").textContent = isLogin
        ? "Sign in to use your saved diet, allergen locks, and addresses."
        : "Set your delivery location, diet, and allergies once — applied automatically across every order.";
    }
    if (!isLogin) {
      if ($("#reg-city")) $("#reg-city").value = currentActiveCity();
      if ($("#reg-address") && !$("#reg-address").value.trim() && state.selectedAddress) {
        $("#reg-address").value = state.selectedAddress;
      }
    }
  }

  async function handleLogin(e) {
    e.preventDefault();
    showAuthError("");
    const btn = $("#login-submit-btn");
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("#login-email").value.trim(),
          password: $("#login-password").value,
        }),
      });
      authEpoch++;
      endConversation();
      state.token = res.token;
      state.user = res.user;
      sessionStorage.setItem("twiggy_token", res.token);
      closeAuthModal();
      updateAuthUI();
      populateProfileForm();
      populatePreferencesForm();
      await refreshCart();
      loadRecommendations();
      if (state.view === "explore") loadExplore();
      if (state.view === "profile") { loadSavedAddresses(); loadProfileOrders(); }
      if (state.view === "genie") loadChatSessions();
      if (state.view === "addresses") loadSavedAddresses();
      if (state.view === "orders") loadOrders();
      if (state.view === "developer") loadSecurityAudit();
      toast(`Welcome back, ${res.user.name.split(" ")[0]}!`, "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      showAuthError(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function handleRegister(e) {
    e.preventDefault();
    showAuthError("");
    const allergens = $$('input[name="reg-allergen"]:checked').map((i) => i.value);
    const chosenCity = $("#reg-city").value;
    const coords = currentGuestCoords();
    const payload = {
      name: $("#reg-name").value.trim(),
      email: $("#reg-email").value.trim(),
      password: $("#reg-password").value,
      city: chosenCity,
      address: $("#reg-address").value.trim() || null,
      diet: $("#reg-diet").value,
      default_budget: Number($("#reg-budget").value) || 500,
      allergens,
    };
    if (registrationPoint && registrationPoint.city === chosenCity) {
      payload.lat = registrationPoint.lat;
      payload.lng = registrationPoint.lng;
    } else if (chosenCity === state.selectedCity && coords.lat != null && coords.lng != null && payload.address === state.selectedAddress) {
      payload.lat = coords.lat;
      payload.lng = coords.lng;
    }
    const btn = $("#register-submit-btn");
    if (btn) btn.disabled = true;
    try {
      const res = await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      authEpoch++;
      endConversation();
      state.token = res.token;
      state.user = res.user;
      sessionStorage.setItem("twiggy_token", res.token);
      closeAuthModal();
      updateAuthUI();
      populateProfileForm();
      populatePreferencesForm();
      await refreshCart();
      loadRecommendations();
      if (state.view === "explore") loadExplore();
      if (state.view === "profile") { loadSavedAddresses(); loadProfileOrders(); }
      if (state.view === "genie") loadChatSessions();
      if (state.view === "addresses") loadSavedAddresses();
      if (state.view === "orders") loadOrders();
      if (state.view === "developer") loadSecurityAudit();
      toast("Account created with active safety preferences!", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      showAuthError(err.message);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function handleLogout(revoke = true) {
    const token = state.token;
    if (token && revoke !== false) {
      fetch("/api/auth/logout",{method:"POST",headers:{Authorization:"Bearer "+token},keepalive:true})
        .then(response=>{if(!response.ok && response.status!==401) throw Error();})
        .catch(()=>toast("Signed out locally. Server sign-out could not be verified.", "error"));
    }
    authEpoch++;
    endConversation();
    state.trackedOrderId = null;
    registrationPoint = null;
    localStorage.removeItem("twiggy_recent_searches");
    sessionStorage.removeItem("twiggy_recent_searches");
    resetFilterState();
    $("#explore-results").replaceChildren();
    $("#cart-badge").textContent = "0";
    $("#active-order-tracker").classList.add("hidden");
    document.querySelectorAll(".modal-backdrop").forEach(d => d.classList.add("hidden"));
    document.querySelectorAll("form").forEach(form => form.reset());
    for (const el of document.querySelectorAll("#cart-drawer-body,#cart-drawer-footer,#order-list,#orders-list,#active-order-tracker,#saved-addresses-list,#profile-saved-addresses-preview,#loc-saved-addresses-list,#prof-active-address-display,#group-modal-body,#menu-modal-body,#security-audit-list,#profile-orders-list")) el.replaceChildren();
    state.token = null;
    state.checkoutInstructions = "";
    state.user = null;
    for (const id of ["dropdown-user-fullname","dropdown-user-email","user-name-label","user-avatar","genie-safety-tags","profile-saved-addresses-preview","orders-list","saved-addresses-list"]) {
      const el = document.getElementById(id);
      if (el) el.textContent = "";
    }
    state.cart = null;
    state.pendingPreview = null;
    state.currentSessionId = null;
    sessionStorage.removeItem("twiggy_token");
    state.activeGroupCode=null;
    $("#friends").open=false;
    $("#friends-form").reset();
    sessionStorage.removeItem("twiggy_address");
    localStorage.removeItem("twiggy_address");
    sessionStorage.removeItem("twiggy_area");
    localStorage.removeItem("twiggy_area");
    sessionStorage.removeItem("twiggy_lat");
    localStorage.removeItem("twiggy_lat");
    sessionStorage.removeItem("twiggy_lng");
    localStorage.removeItem("twiggy_lng");
    state.selectedAddress = "";
    state.selectedArea = "";
    state.selectedLat = null;
    state.selectedLng = null;
    stopGenieTracking();
    if (state.orderEventSource) {
      state.orderEventSource.close();
      state.orderEventSource = null;
    }
    updateAuthUI();
    toast("Signed out.", "info");
    switchView("home");
  }

