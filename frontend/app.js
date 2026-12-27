// Entry point: event bindings and bootstrap. Loaded last.
  // --- Event Bindings ---

    async function copyText(value, message) {
      try {
        await navigator.clipboard.writeText(value);
        toast(message, "success");
      } catch {
        toast("Clipboard unavailable. Allow clipboard access on HTTPS or localhost.", "error");
      }
    }

  function bindEvents() {
    welcome = $("#chat-messages .chat-welcome")?.cloneNode(true);
    const header = $(".site-header");
    const sizeHeader = () => document.documentElement.style.setProperty("--back-offset", (header.offsetHeight+6)+"px");
    sizeHeader();
    new ResizeObserver(sizeHeader).observe(header);
    $("#mobile-nav-back").onclick=()=>{ $("#mobile-nav").classList.add("hidden"); $("#mobile-menu-btn").focus(); };
    $("#profile-dropdown-menu-back").onclick=()=>{ closeProfileDropdown(); $("#user-chip-btn").focus(); };
    $("#page-back").addEventListener("click", () => {
      if(state.view==="addresses" && $("#addr-edit-id").value){
        resetAddressForm();
        return;
      }
      if (history.state?.twiggy) history.back();
      else switchView("home");
    });
    document.addEventListener("keydown",e=>{
      if ((e.key === "Enter" || e.key === " ") && e.target.matches("article.rest-card")) {
        e.preventDefault();
        e.target.click();
      }
    });
    $("#reg-gps").addEventListener("click", async () => {
      const info = $("#reg-gps-info");
      const button = $("#reg-gps");
      button.disabled = true;
      info.textContent = "Checking location…";
      try {
        const {coords} = await new Promise((resolve, reject) => navigator.geolocation.getCurrentPosition(resolve, reject,
          {enableHighAccuracy:true, timeout:12000, maximumAge:0}));
        const geo = await api("/api/location/reverse-geocode", {
          method:"POST", body:JSON.stringify({lat:coords.latitude, lng:coords.longitude})
        });
        if (!geo.supported) throw new Error(geo.message);
        registrationPoint = geo;
        $("#reg-city").value = geo.city;
        $("#reg-address").value = geo.address;
        info.textContent = "Approximate location (±" + Math.round(coords.accuracy) + " m). Check your delivery address.";
      } catch (error) {
        registrationPoint = null;
          info.textContent = error.code === 1 ? "Location permission denied. Choose a city and enter your address." : error.message || "Select your city manually.";
      } finally { button.disabled = false; }
    });
    for (const id of ["reg-address","reg-city"]) document.getElementById(id).addEventListener("input", () => {
      registrationPoint = null;
      $("#reg-gps-info").textContent = "";
    });
    for (const id of ["addr-city","addr-street","addr-pincode"]) document.getElementById(id).addEventListener("input", () => {
      addressRequest++;
      $("#addr-gps-status")?.classList.add("hidden");
      $("#addr-lat").value = $("#addr-lng").value = "";
    });
    let previousFocus;
    const dialogs = document.querySelectorAll(".modal-backdrop");
    const activeDialog = () => Array.from(dialogs).filter(d => !d.classList.contains("hidden")).pop();
    const observer = new MutationObserver(() => {
      const dialog = activeDialog();
      if (dialog && !dialog.contains(document.activeElement)) {
        previousFocus = document.activeElement;
        dialog.querySelector("button:not(:disabled),input:not([type=hidden])")?.focus();
      } else if (!dialog && previousFocus) {
        previousFocus.focus();
        previousFocus = null;
      }
    });
    dialogs.forEach(d => observer.observe(d,{attributes:true, attributeFilter:["class"]}));
    document.addEventListener("keydown", e => {
      const dialog = activeDialog();
      if (!dialog) return;
      if (e.key === "Escape") {
        e.stopImmediatePropagation();
        dialog.querySelector(".icon-close")?.click();
      } else if (e.key === "Tab") {
        const tabs = Array.from(dialog.querySelectorAll("button,input,textarea,select,a[href]")).filter(el => !el.disabled && el.getClientRects().length);
        if (!tabs.length) return;
        if (document.activeElement === (e.shiftKey ? tabs[0] : tabs.at(-1))) {
          e.preventDefault();
          (e.shiftKey ? tabs.at(-1) : tabs[0]).focus();
        }
      }
    }, true);
    $("#nav-brand-btn")?.addEventListener("click", () => switchView("home"));
    $$(".nav-link, .mobile-nav-link, .footer-link").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (btn.dataset.view) switchView(btn.dataset.view);
      })
    );
    $("#mobile-menu-btn")?.addEventListener("click", () =>
      $("#mobile-nav")?.classList.toggle("hidden")
    );
    $("#header-city-btn")?.addEventListener("click", openCityModal);
    $("#mobile-city-btn")?.addEventListener("click", openCityModal);
    $("#hero-location-btn")?.addEventListener("click", openCityModal);
    $("#explore-city-btn")?.addEventListener("click", openCityModal);
    $("#prof-change-city-btn")?.addEventListener("click", openCityModal);
    $("#close-city-btn")?.addEventListener("click", closeCityModal);
    $("#city-cancel-btn")?.addEventListener("click", closeCityModal);
    $("#city-keep-cart-btn")?.addEventListener("click", closeCityModal);
    $("#city-clear-switch-btn")?.addEventListener("click", () => applyCitySelection(true));
    $("#city-apply-btn")?.addEventListener("click", () => applyCitySelection(false));
    $("#use-gps-btn")?.addEventListener("click", handleUseCurrentLocation);
    $("#city-search-input")?.addEventListener("input", (e) => {
      clearTimeout(state.locSearchTimer);
      const val = e.target.value;
      if (!val.trim()) {
        const box = $("#location-search-results");
        if (box) { box.innerHTML = ""; box.classList.add("hidden"); }
        return;
      }
      state.locSearchTimer = setTimeout(() => searchLocationsLive(val), 160);
    });
    $("#city-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "city-modal-backdrop") closeCityModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeHeroSuggest();
        closeProfileDropdown();
        const overlays=$$(".modal-backdrop:not(.hidden)");
        if(overlays.length) overlays[overlays.length-1].querySelector(".icon-close")?.click();
        else $("#mobile-nav").classList.add("hidden");
      }
    });

    $("#nav-search-btn")?.addEventListener("click", () => {
      resetFilterState();
      if ($("#explore-query")) $("#explore-query").value = "";
      switchView("explore");
      setTimeout(() => $("#explore-query")?.focus(), 80);
    });

    // Homepage Hero Search & Category Carousel Arrows
    $("#hero-search-form")?.addEventListener("submit", submitHeroSearch);
    $("#hero-search-input")?.addEventListener("input", (e) => {
      clearTimeout(state.heroSuggestTimer);
      const val = e.target.value;
      if (!val.trim()) {
        showEmptySearchSuggestions();
        return;
      }
      state.heroSuggestTimer = setTimeout(() => fetchHeroSuggestions(val), 180);
    });
    $("#hero-search-input")?.addEventListener("focus", (e) => {
      if (e.target.value.trim()) fetchHeroSuggestions(e.target.value);
      else showEmptySearchSuggestions();
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest("#hero-search-wrap")) {
        closeHeroSuggest();
      }
      if (!e.target.closest("#profile-dropdown-wrap")) {
        closeProfileDropdown();
      }
    });
    $("#cat-scroll-prev")?.addEventListener("click", () => {
      $("#home-cuisine-gallery")?.scrollBy({ left: -360, behavior: "smooth" });
    });
    $("#cat-scroll-next")?.addEventListener("click", () => {
      $("#home-cuisine-gallery")?.scrollBy({ left: 360, behavior: "smooth" });
    });
    window.addEventListener("resize", updateCarouselArrows);
    $$("[data-hero-cat]").forEach((btn) =>
      btn.addEventListener("click", () => {
        setExploreMode("restaurants");
        resetFilterState();
        const value = btn.dataset.heroCat;
        const dish = isDishCategory(value);
        if (dish) setExploreMode("dishes");
        else state.filters.cuisine = value;
        if ($("#explore-query")) $("#explore-query").value = dish ? value : "";
        switchView("explore");
      })
    );

    $("#hero-ask-genie-btn")?.addEventListener("click", () => switchView("genie"));
    $("#home-genie-band-btn")?.addEventListener("click", () => switchView("genie"));

    $("#home-recs-signin-btn")?.addEventListener("click", () => openAuthModal("login"));
    $("#hero-explore-btn")?.addEventListener("click", () => {
      setExploreMode("restaurants");
      resetFilterState();
      if ($("#explore-query")) $("#explore-query").value = "";
      switchView("explore");
    });
    $("#home-see-all-rests-btn")?.addEventListener("click", () => {
      setExploreMode("restaurants");
      resetFilterState();
      if ($("#explore-query")) $("#explore-query").value = "";
      switchView("explore");
    });
    $("#home-see-all-dishes-btn")?.addEventListener("click", () => {
      setExploreMode("dishes");
      resetFilterState();
      if ($("#explore-query")) $("#explore-query").value = "";
      switchView("explore");
    });
    $("#home-see-all-cuisines-btn")?.addEventListener("click", () => {
      setExploreMode("restaurants");
      resetFilterState();
      if ($("#explore-query")) $("#explore-query").value = "";
      switchView("explore");
    });
    $("#home-to-profile-btn")?.addEventListener("click", () => switchView("preferences"));
    $("#home-recs-refresh-btn")?.addEventListener("click", loadRecommendations);
    $("#orders-to-genie-btn")?.addEventListener("click", () => switchView("genie"));
    $("#refresh-orders-btn")?.addEventListener("click", loadOrders);

    // Developer / MCP copy & refresh controls
    const copyMcpUrl = () => {
      copyText(`${window.location.origin}/mcp`, "MCP endpoint URL copied!");
    };
    $("#copy-mcp-url-btn")?.addEventListener("click", copyMcpUrl);
    $("#dev-copy-mcp-btn")?.addEventListener("click", copyMcpUrl);
    $("#copy-user-token-btn")?.addEventListener("click", () => {
      if (!requireAuth()) return;
      copyText(state.token, "Bearer token copied for MCP client!");
    });
    $("#dev-refresh-audit-btn")?.addEventListener("click", loadSecurityAudit);

    $$(".prompt-card, .genie-mini-chip").forEach((c) =>
      c.addEventListener("click", () => {
        switchView("genie");
        if (state.user) sendGenieMessage(c.dataset.prompt);
        else {
          $("#chat-input").value = c.dataset.prompt;
          openAuthModal("login");
        }
      })
    );
    $("#chat-messages").addEventListener("click", e => {
      const chip = e.target.closest("[data-chat]");
      if (chip) sendGenieMessage(chip.dataset.chat);
    });

    // Explore & Filters Drawer
    $("#tab-restaurants")?.addEventListener("click", () => {
      Object.assign(state.filters, {diet:"", spice:"", maxPrice:""});
      syncFiltersUiFromState();
      setExploreMode("restaurants");
      loadExplore();
    });
    $("#tab-dishes")?.addEventListener("click", () => {
      setExploreMode("dishes");
      loadExplore();
    });
    $("#apply-filters-btn")?.addEventListener("click", loadExplore);
    $("#explore-query")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") loadExplore();
    });
    $("#open-filters-btn")?.addEventListener("click", openFiltersDrawer);
    $("#close-filters-btn")?.addEventListener("click", closeFiltersDrawer);
    $("#filters-apply-btn")?.addEventListener("click", applyFiltersFromDrawer);
    $("#filters-clear-btn")?.addEventListener("click", clearAllFilters);
    $("#filters-drawer-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "filters-drawer-backdrop") closeFiltersDrawer();
    });
    $("#reset-filters-btn")?.addEventListener("click", clearAllFilters);

    // Menu modal
    $("#close-menu-btn")?.addEventListener("click", () =>
      $("#menu-modal-backdrop")?.classList.add("hidden")
    );
    $("#menu-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "menu-modal-backdrop") e.target.classList.add("hidden");
    });
    $("#menu-search-input")?.addEventListener("input", loadCurrentMenu);
    $("#menu-show-restricted")?.addEventListener("change", loadCurrentMenu);
    $("#start-group-from-menu-btn")?.addEventListener("click", startGroupOrderFromMenu);

    // Cart drawer
    $("#open-cart-btn")?.addEventListener("click", openCartDrawer);
    $("#close-cart-btn").addEventListener("click", () => {
      if(state.placingOrder) return;
      if($("#cart-place-order-btn")){
        state.pendingPreview=null;
        renderCartDrawer();
        return;
      }
      $("#cart-drawer-backdrop").classList.add("hidden");
    });
    $("#cart-drawer-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "cart-drawer-backdrop") e.target.classList.add("hidden");
    });

    // Auth side drawer
    $("#auth-open-btn")?.addEventListener("click", () => openAuthModal("login"));
    $("#auth-signup-btn")?.addEventListener("click", () => openAuthModal("register"));
    $("#mobile-signin-btn")?.addEventListener("click", () => openAuthModal("login"));
    $("#mobile-signup-btn")?.addEventListener("click", () => openAuthModal("register"));
    $("#hero-create-account-btn")?.addEventListener("click", () => openAuthModal("register"));
    $("#switch-to-signup-link")?.addEventListener("click", () => switchAuthTab("register"));
    $("#switch-to-signin-link")?.addEventListener("click", () => switchAuthTab("login"));
    $$("[data-toggle-pw]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const input = document.getElementById(btn.dataset.togglePw);
        if (!input) return;
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        btn.textContent = show ? "Hide" : "Show";
        btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
      })
    );
    $("#user-chip-btn")?.addEventListener("click", (e) => {
      e.stopPropagation();
      const menu = $("#profile-dropdown-menu");
      if (!menu) return;
      const willOpen = menu.classList.contains("hidden");
      menu.classList.toggle("hidden", !willOpen);
      $("#user-chip-btn")?.setAttribute("aria-expanded", String(willOpen));
    });
    $("#dropdown-profile-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      switchView("profile");
    });
    $("#dropdown-addresses-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      switchView("addresses");
    });
    $("#dropdown-prefs-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      switchView("preferences");
    });
    $("#dropdown-orders-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      switchView("orders");
    });
    $("#dropdown-help-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      switchView("help");
    });
    $("#dropdown-logout-btn")?.addEventListener("click", () => {
      closeProfileDropdown();
      handleLogout();
    });
    $("#profile-manage-addresses-btn")?.addEventListener("click", () => switchView("addresses"));
    $("#help-to-dev-btn")?.addEventListener("click", () => switchView("developer"));
    $("#loc-manage-addresses-btn")?.addEventListener("click", () => {
      delete $("#city-modal-backdrop").dataset.fromCart;
      closeCityModal();
      switchView("addresses");
    });
    $("#mobile-logout-btn")?.addEventListener("click", handleLogout);
    $("#close-auth-btn")?.addEventListener("click", closeAuthModal);
    $("#auth-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "auth-modal-backdrop") closeAuthModal();
    });
    $("#auth-tab-login")?.addEventListener("click", () => switchAuthTab("login"));
    $("#auth-tab-register")?.addEventListener("click", () => switchAuthTab("register"));
    $("#reg-city")?.addEventListener("change", (e) => {
      const picked = e.target.value;
      const addrInput = $("#reg-address");
      if (!addrInput) return;
      const cur = addrInput.value.trim();
      const defaults = Object.values(state.meta.city_default_addresses || {});
      const otherCities = SUPPORTED_CITIES.filter((c) => c !== picked);
      const mentionsOtherCity = otherCities.some((c) => cur.toLowerCase().includes(c.toLowerCase()));
      if (!cur || defaults.includes(cur) || cur === state.selectedAddress || mentionsOtherCity) {
        addrInput.value = defaultAddressForCity(picked);
      }
    });
    $("#login-form")?.addEventListener("submit", handleLogin);
    $("#register-form")?.addEventListener("submit", handleRegister);
    $("#logout-btn")?.addEventListener("click", handleLogout);

    // My Profile, Saved Addresses, Password, Preferences & Group Orders
    $("#profile-info-form")?.addEventListener("submit", handleSaveProfileInfo);
    $("#change-password-form")?.addEventListener("submit", handleChangePassword);
    $("#full-address-form")?.addEventListener("submit", handleSaveFullAddress);
    $("#addr-cancel-edit-btn")?.addEventListener("click", resetAddressForm);
    $("#addr-use-gps-btn")?.addEventListener("click", handleAddrGpsAutofill);
    $("#addr-city")?.addEventListener("change", syncAddressFormCityState);
    $$(".addr-label-pill").forEach((b) =>
      b.addEventListener("click", () => setAddrLabelPill(b.dataset.addrLabel))
    );
    $("#profile-view-orders-btn")?.addEventListener("click", () => switchView("orders"));
    $("#preferences-form")?.addEventListener("submit", handleSavePreferences);
    $("#voice-prefs-form")?.addEventListener("submit", handleSaveVoicePrefs);
    $("#friends-start").addEventListener("click",startGroupOrderFromMenu);
    $("#friends-resume").onclick=()=>openGroupOrder(state.activeGroupCode);
    $("#friends-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const code = $("#join-group-code")?.value.trim();
      if (code) openGroupOrder(code);
    });
    $("#close-group-btn").addEventListener("click",backFromGroup);
    $("#group-modal-backdrop")?.addEventListener("click", (e) => {
      if (e.target.id === "group-modal-backdrop") backFromGroup();
    });

    // Genie chat
    $("#chat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      sendGenieMessage($("#chat-input")?.value || "");
    });
    $("#new-chat-btn")?.addEventListener("click", () => {
      endConversation(false);
      const msgs = $("#chat-messages");
      if (msgs) {
        msgs.innerHTML = `
        <div class="chat-welcome">
          <h3>Fresh conversation started</h3>
          <p>Ask in English or Hinglish, or tap the mic to order by voice.</p>
        </div>`;
      }
      loadChatSessions();
    });
    $("#voice-mic-btn")?.addEventListener("click", toggleVoiceInput);
    $("#tts-toggle-btn")?.addEventListener("click", () => {
      state.ttsEnabled = !state.ttsEnabled;
      applyVoiceSettingsToGenieUI();
      toast(`Voice read-aloud ${state.ttsEnabled ? "enabled" : "disabled"}.`, "info");
    });
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
