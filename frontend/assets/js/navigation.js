// Twiggy Genie: navigation. Shares global scope; load order is set in index.html.
  // --- Navigation ---

  function closeProfileDropdown() {
    $("#profile-dropdown-menu")?.classList.add("hidden");
    $("#user-chip-btn")?.setAttribute("aria-expanded", "false");
  }

  let requestNumber = 0;
  let registrationPoint = null;

  function restoreLocation() {
    const [name, query] = location.hash.slice(1).split("?");
    const view = Array.from(document.querySelectorAll(".view")).some(v => v.id === "view-" + name) ? name : "home";
    if (view === "explore") {
      const params = new URLSearchParams(query);
      resetFilterState();
      setExploreMode(params.get("mode"));
      $("#explore-query").value = params.get("q") || "";
      for (const key of Object.keys(state.filters)) {
        if (params.has(key)) state.filters[key] = key === "openOnly" ? params.get(key) === "true" : params.get(key);
      }
    }
    switchView(view, false);
  }

  function switchView(viewName, push = true) {
    if (!document.getElementById("view-" + viewName)) return;
    if (push && location.hash.split("?")[0] !== "#" + viewName) {
      history.pushState({twiggy:true}, "", "#" + viewName);
    }
    if (state.view === "orders" && viewName !== "orders") state.orderEventSource?.close();
    $("#page-back").classList.toggle("hidden",viewName==="home" && !history.state?.twiggy);
    state.view = viewName;
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
    $$(".nav-link").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    $("#mobile-nav").classList.add("hidden");
    closeHeroSuggest();
    closeProfileDropdown();


    if (viewName === "explore") {
      syncFiltersUiFromState();
      loadExplore();
    }
    if (viewName === "genie") {
      syncGenieTracking();
      const stored = sessionStorage.getItem("twiggy_chat");
      if (state.user && !state.currentSessionId && stored && stored.startsWith(state.user.id + "/")) loadChatMessages(stored.split("/")[1]);
      else loadChatSessions();
      renderGenieSafetyTags();
      applyVoiceSettingsToGenieUI();
    }
    if (viewName === "orders") loadOrders();
    if (viewName !== "genie") stopGenieTracking();
    if (viewName === "profile") {
      populateProfileForm();
      loadSavedAddresses();
      loadProfileOrders();
    }
    if (viewName === "addresses") {
      syncAddressFormCityState();
      loadSavedAddresses();
    }
    if (viewName === "preferences") {
      populatePreferencesForm();
    }
    if (viewName === "developer") {
      renderDeveloperPage();
      loadMcpToolsCatalog();
      loadSecurityAudit();
    }
    if (viewName === "home") {
      loadRecommendations();
      requestAnimationFrame(updateCarouselArrows);
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function requireAuth(promptMsg = "Please sign in to continue.") {
    if (!state.user) {
      toast(promptMsg, "info");
      openAuthModal("login");
      return false;
    }
    return true;
  }

