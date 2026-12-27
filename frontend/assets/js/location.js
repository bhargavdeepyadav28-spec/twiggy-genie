// Twiggy Genie: location. Shares global scope; load order is set in index.html.
  // --- Functional Location Selection Slide-Over Drawer (Search + PIN + GPS + Saved Addresses + 13 Cities) ---

  const SUPPORTED_CITIES = [
    "Hyderabad", "Warangal", "Kollapur", "Vijayawada", "Guntur",
    "Visakhapatnam", "Tirupati", "Kurnool",
    "Bengaluru", "Chennai", "Mumbai", "Delhi", "Pune",
  ];

  function getSupportedCities() {
    if (Array.isArray(state.meta.cities) && state.meta.cities.length) {
      return state.meta.cities;
    }
    return SUPPORTED_CITIES;
  }

  function defaultAddressForCity(city) {
    const map = state.meta.city_default_addresses || {};
    return map[city] || "";
  }

  function defaultCoordsForCity(city) {
    const map = state.meta.city_coordinates || {};
    const c = map[city];
    return c ? { lat: Number(c.lat), lng: Number(c.lng) } : { lat: null, lng: null };
  }

  function stateForCity(city) {
    const map = state.meta.city_states || {};
    return map[city] || "";
  }

  function updateCoordsPreview() {
    const el = $("#city-coords-preview");
    if (!el) return;
    if (Number.isFinite(state.cityModalDraftLat) && Number.isFinite(state.cityModalDraftLng)) {
      el.textContent = `GPS coordinates: ${state.cityModalDraftLat.toFixed(4)}° N, ${state.cityModalDraftLng.toFixed(4)}° E`;
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  }

  function setGpsBanner(kind, htmlMessage) {
    const banner = $("#gps-status-banner");
    if (!banner) return;
    if (!kind || !htmlMessage) {
      banner.innerHTML = "";
      banner.className = "gps-status-banner hidden";
      return;
    }
    banner.className = `gps-status-banner ${kind}`;
    banner.innerHTML = htmlMessage;
  }

  async function renderSavedAddressesInLocationDrawer() {
    const section = $("#loc-saved-addresses-section");
    const list = $("#loc-saved-addresses-list");
    if (!section || !list) return;
    if (!state.user || !state.token) {
      section.classList.add("hidden");
      list.innerHTML = "";
      return;
    }
    try {
      const res = await api("/api/addresses");
      const items = res.addresses || [];
      if (!items.length) {
        section.classList.add("hidden");
        list.innerHTML = "";
        return;
      }
      section.classList.remove("hidden");
      list.innerHTML = items
        .map((a, idx) => {
          const isCurrent = state.user.city === a.city && state.user.address === a.address;
          return `
            <button type="button" class="loc-saved-row ${isCurrent ? "active" : ""}" data-saved-loc-idx="${idx}">
              <span class="loc-saved-main">
                <strong>${esc(a.label)} · ${esc(a.city)}</strong>
                <span>${esc(a.address)}</span>
              </span>
              <span class="suggest-item-right">${isCurrent ? "Active" : "Use"}</span>
            </button>`;
        })
        .join("");
      list.querySelectorAll("[data-saved-loc-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const picked = items[Number(btn.dataset.savedLocIdx)];
          if (!picked) return;
          state.cityModalDraft = picked.city;
          state.cityModalDraftArea = picked.label || "";
          const dc = defaultCoordsForCity(picked.city);
          state.cityModalDraftLat = dc.lat;
          state.cityModalDraftLng = dc.lng;
          if ($("#city-custom-address")) $("#city-custom-address").value = picked.address;
          $("#city-modal-error").classList.add("hidden");
          $("#city-cart-warning").classList.add("hidden");
          setGpsBanner(
            "success",
            `<strong>Selected saved address: ${esc(picked.label)} (${esc(picked.city)}).</strong> Click <em>Confirm location</em> to apply.`
          );
          updateCoordsPreview();
          renderCityOptions();
        });
      });
    } catch {
      section.classList.add("hidden");
    }
  }

  function renderCityOptions() {
    const grid = $("#city-selector-grid");
    if (!grid) return;
    const cities = getSupportedCities();
    const heading = $("#loc-supported-heading");
    if (heading) heading.textContent = `Supported demo cities (${cities.length})`;
    grid.innerHTML = cities
      .map((city) => {
        const selected = city === state.cityModalDraft;
        const st = stateForCity(city);
        const sub = st || defaultAddressForCity(city).replace(`, ${city}`, "").replace(", New Delhi", "") || "Demo city";
        return `
          <button type="button" class="city-option ${selected ? "selected" : ""}" data-city-choice="${esc(city)}" aria-pressed="${selected ? "true" : "false"}">
            <span>
              <span class="city-option-name">${esc(city)}</span>
              <span class="city-option-sub">${esc(sub)}</span>
            </span>
            <span class="city-option-check" aria-hidden="true">✓</span>
          </button>`;
      })
      .join("");
    grid.querySelectorAll("[data-city-choice]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const picked = btn.dataset.cityChoice;
        state.cityModalDraft = picked;
        state.cityModalDraftArea = "";
        const dc = defaultCoordsForCity(picked);
        state.cityModalDraftLat = state.user && state.user.city === picked ? state.user.lat : dc.lat;
        state.cityModalDraftLng = state.user && state.user.city === picked ? state.user.lng : dc.lng;
        $("#city-modal-error").classList.add("hidden");
        $("#city-cart-warning").classList.add("hidden");
        setGpsBanner("", "");
        const addrInput = $("#city-custom-address");
        if (addrInput) {
          addrInput.value =
            state.user && state.user.city === picked
              ? state.user.address
              : defaultAddressForCity(picked);
        }
        updateCoordsPreview();
        renderCityOptions();
      })
    );
  }

  async function searchLocationsLive(rawQuery) {
    const box = $("#location-search-results");
    if (!box) return;
    const q = (rawQuery || "").trim();
    if (!q) {
      box.innerHTML = "";
      box.classList.add("hidden");
      return;
    }
    const seq = ++state.locSearchSeq;
    box.classList.remove("hidden");
    box.innerHTML = `<div class="suggest-empty">Searching cities, areas, streets &amp; PIN codes…</div>`;

    try {
      const res = await api(`/api/location/search?q=${encodeURIComponent(q)}&limit=10`);
      if (seq !== state.locSearchSeq) return;
      const items = res.results || [];
      const totalCities = getSupportedCities().length;
      if (!items.length) {
        box.innerHTML = `<div class="suggest-empty">No matching area or PIN code in our ${totalCities} supported demo cities (Telangana, Andhra Pradesh &amp; 5 metros). Choose a supported city below.</div>`;
        return;
      }
      box.innerHTML = items
        .map(
          (loc, idx) => `
          <button type="button" class="loc-result-row" data-loc-idx="${idx}">
            <span class="loc-result-main">
              <strong>${esc(loc.type === "city" ? loc.city : `${loc.area}, ${loc.city}`)}</strong>
              <span>${esc(loc.address)}</span>
            </span>
            <span class="loc-result-meta">
              ${loc.pincode ? `<span class="pin-chip">${esc(loc.pincode)}</span>` : ""}
              <span class="suggest-item-right">${loc.type === "city" ? "City" : "Area"}</span>
            </span>
          </button>`
        )
        .join("");
      box.querySelectorAll("[data-loc-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const picked = items[Number(btn.dataset.locIdx)];
          if (!picked) return;
          state.cityModalDraft = picked.city;
          state.cityModalDraftArea = picked.area.includes("City center") ? "" : picked.area;
          state.cityModalDraftLat = picked.lat;
          state.cityModalDraftLng = picked.lng;
          if ($("#city-custom-address")) $("#city-custom-address").value = picked.address;
          if ($("#city-search-input")) $("#city-search-input").value = "";
          box.innerHTML = "";
          box.classList.add("hidden");
          $("#city-modal-error").classList.add("hidden");
          $("#city-cart-warning").classList.add("hidden");
          setGpsBanner("success", `<strong>Selected ${esc(picked.area)}, ${esc(picked.city)}${picked.pincode ? ` (${esc(picked.pincode)})` : ""}.</strong> Click <em>Confirm location</em> to update listings and ETAs.`);
          updateCoordsPreview();
          renderCityOptions();
        });
      });
    } catch (err) {
      if (err.name === "AbortError") return;
      if (seq !== state.locSearchSeq) return;
      box.innerHTML = `<div class="suggest-empty">${esc(err.message || "Could not search locations.")}</div>`;
    }
  }

  function isGeolocationAllowedOrigin() {
    const host = window.location.hostname;
    return Boolean(window.isSecureContext || host === "localhost" || host === "127.0.0.1" || host === "::1");
  }

  function handleUseCurrentLocation() {
    const btn = $("#use-gps-btn");
    const sub = $("#gps-btn-sub");
    const cityCount = getSupportedCities().length;
    $("#city-modal-error").classList.add("hidden");

    if (!isGeolocationAllowedOrigin()) {
      setGpsBanner(
        "warning",
        `<strong>Secure connection required:</strong> Browser GPS works on <code>localhost</code> during development or over <strong>HTTPS</strong> after deployment. Please pick one of the ${cityCount} demo cities manually below.`
      );
      return;
    }

    if (!("geolocation" in navigator)) {
      setGpsBanner(
        "error",
        `<strong>GPS unavailable:</strong> Your browser does not support geolocation. Please search or select one of the ${cityCount} supported demo cities below.`
      );
      return;
    }

    btn.disabled = true;
    btn.classList.add("loading");
    const request=++cityRequest, gpsEpoch=authEpoch, initialCity=state.cityModalDraft, initialAddress=$("#city-custom-address")?.value;
    if (sub) sub.textContent = "Waiting for browser permission…";
    setGpsBanner("loading", "<strong>Detecting your location…</strong> Please allow location access when your browser prompts you.");

    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const lat = Number(pos.coords.latitude);
        const lng = Number(pos.coords.longitude);
        if (sub) sub.textContent = "Identifying delivery city…";
        try {
          const geo = await api("/api/location/reverse-geocode", {
            method: "POST",
            body: JSON.stringify({ lat, lng }),
          });
          if(request!==cityRequest || gpsEpoch!==authEpoch || initialCity!==state.cityModalDraft || initialAddress!==$("#city-custom-address")?.value)return;
          if (geo.supported) {
            state.cityModalDraft = geo.city;
            state.cityModalDraftArea = geo.area || "";
            state.cityModalDraftLat = geo.lat;
            state.cityModalDraftLng = geo.lng;
            if ($("#city-custom-address")) $("#city-custom-address").value = geo.address;
            updateCoordsPreview();
            renderCityOptions();
            const srcLabel = (geo.source === "external_geocoder" ? "reverse geocoding" : "coordinate match")+" · GPS ±"+Math.round(pos.coords.accuracy)+" m";
            setGpsBanner(
              "success",
              `<strong>Detected ${esc(geo.area)}, ${esc(geo.city)}${geo.pincode ? ` (${esc(geo.pincode)})` : ""}</strong> (${esc(srcLabel)}). Click <em>Confirm location</em> to update restaurants, ETAs, and Genie.`
            );
          } else {
            setGpsBanner(
              "unsupported",
              `<strong>Service unavailable at your location.</strong> ${esc(geo.message)}`
            );
          }
        } catch (err) {
      if (err.name === "AbortError") return;
          if(request!==cityRequest)return;
          setGpsBanner(
            "error",
            `<strong>Could not verify city:</strong> ${esc(err.message || "Reverse geocoding failed.")} Please select a supported city manually below.`
          );
        } finally {
          if(request!==cityRequest)return;
          btn.disabled = false;
          btn.classList.remove("loading");
          if (sub) sub.textContent = "Uses browser GPS on localhost or HTTPS";
        }
      },
      (err) => {
        if(request!==cityRequest)return;
        btn.disabled = false;
        btn.classList.remove("loading");
        if (sub) sub.textContent = "Uses browser GPS on localhost or HTTPS";
        if (err.code === 1) {
          setGpsBanner(
            "warning",
            `<strong>Location permission denied.</strong> Allow location access in your browser settings to use GPS, or select one of the ${cityCount} supported demo cities manually below.`
          );
        } else if (err.code === 2) {
          setGpsBanner(
            "error",
            "<strong>Location unavailable.</strong> Your device could not determine a GPS position. Please search or select a supported demo city manually below."
          );
        } else if (err.code === 3) {
          setGpsBanner(
            "warning",
            `<strong>Location request timed out.</strong> Please try again or pick one of the ${cityCount} supported demo cities manually below.`
          );
        } else {
          setGpsBanner(
            "error",
            `<strong>Unable to get location.</strong> Please select one of the ${cityCount} supported demo cities manually below.`
          );
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  }

  function openCityModal() {
    $("#mobile-nav")?.classList.add("hidden");
    const active = currentActiveCity();
    const coords = currentGuestCoords();
    state.cityModalDraft = active;
    state.cityModalDraftArea = state.selectedArea || "";
    state.cityModalDraftLat = coords.lat != null ? coords.lat : defaultCoordsForCity(active).lat;
    state.cityModalDraftLng = coords.lng != null ? coords.lng : defaultCoordsForCity(active).lng;
    state.cityModalPendingClear = false;
    $("#city-modal-error").classList.add("hidden");
    $("#city-cart-warning").classList.add("hidden");
    if ($("#city-search-input")) $("#city-search-input").value = "";
    if ($("#location-search-results")) {
      $("#location-search-results").innerHTML = "";
      $("#location-search-results").classList.add("hidden");
    }
    setGpsBanner("", "");
    const addrInput = $("#city-custom-address");
    if (addrInput) {
      addrInput.value = state.user ? state.user.address : (state.selectedAddress || defaultAddressForCity(active));
    }
    updateCoordsPreview();
    renderCityOptions();
    renderSavedAddressesInLocationDrawer();
    $("#city-modal-backdrop").classList.remove("hidden");
  }

  function closeCityModal() {
    cityRequest++;
    $("#use-gps-btn").disabled=false;
    $("#use-gps-btn").classList.remove("loading");
    const cityPanel=$("#city-modal-backdrop");
    if(cityPanel.dataset.fromCart){
      delete cityPanel.dataset.fromCart;
      if(state.user) openCartDrawer();
    }
    $("#city-modal-backdrop").classList.add("hidden");
    $("#city-cart-warning").classList.add("hidden");
    $("#city-modal-error").classList.add("hidden");
    setGpsBanner("", "");
    state.cityModalPendingClear = false;
  }

  async function applyCitySelection(clearIncompatibleCart = false) {
    const chosenCity = state.cityModalDraft || currentActiveCity();
    const customAddr = ($("#city-custom-address")?.value || "").trim() || defaultAddressForCity(chosenCity);
    const chosenLat = Number.isFinite(state.cityModalDraftLat) ? state.cityModalDraftLat : defaultCoordsForCity(chosenCity).lat;
    const chosenLng = Number.isFinite(state.cityModalDraftLng) ? state.cityModalDraftLng : defaultCoordsForCity(chosenCity).lng;
    const errEl = $("#city-modal-error");
    const warnEl = $("#city-cart-warning");
    errEl.classList.add("hidden");

    // Logged-out guest mode: validate supported city and persist city + address + coordinates locally
    if (!state.user) {
      const supported = getSupportedCities();
      if (!supported.includes(chosenCity)) {
        errEl.textContent = `Please choose one of our ${supported.length} supported demo cities.`;
        errEl.classList.remove("hidden");
        return;
      }
      state.selectedArea = state.cityModalDraftArea || "";
      state.selectedAddress = customAddr;
      state.selectedLat = chosenLat;
      state.selectedLng = chosenLng;
      localStorage.setItem("twiggy_city", chosenCity);
      sessionStorage.setItem("twiggy_area", state.selectedArea);
      sessionStorage.setItem("twiggy_address", customAddr);
      if (chosenLat != null) sessionStorage.setItem("twiggy_lat", String(chosenLat));
      if (chosenLng != null) sessionStorage.setItem("twiggy_lng", String(chosenLng));
      syncCityLabels(chosenCity);
      closeCityModal();
      await loadRecommendations();
      if (state.view === "explore") await loadExplore();
      toast(`Delivery location set to ${state.selectedArea ? `${state.selectedArea}, ` : ""}${chosenCity}.`, "success");
      return;
    }

    // Logged-in user: check incompatible cart items cleanly before calling backend
    if (
      !clearIncompatibleCart &&
      state.cart &&
      state.cart.item_count > 0 &&
      state.cart.restaurant_city &&
      state.cart.restaurant_city !== chosenCity
    ) {
      $("#city-cart-warning-text").textContent =
        `Your cart has ${state.cart.item_count} item(s) from ${state.cart.restaurant_name} (${state.cart.restaurant_city}). ` +
        `Clear your cart to switch delivery to ${chosenCity}?`;
      warnEl.classList.remove("hidden");
      state.cityModalPendingClear = true;
      return;
    }

    const applyBtn = $("#city-apply-btn");
    applyBtn.disabled = true;
    try {
      const payload = {
        city: chosenCity,
        clear_incompatible_cart: Boolean(clearIncompatibleCart),
      };
      if (customAddr) payload.address = customAddr;
      if (Number.isFinite(chosenLat) && Number.isFinite(chosenLng)) {
        payload.lat = chosenLat;
        payload.lng = chosenLng;
      }
      const res = await api("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.user = res.user;
      state.selectedArea = state.cityModalDraftArea || "";
      state.selectedAddress = res.user.address;
      state.selectedLat = res.user.lat;
      state.selectedLng = res.user.lng;
      if (res.cart) {
        state.cart = res.cart;
        $("#cart-badge").textContent = String(res.cart.item_count || 0);
      }
      state.pendingPreview = null;
      localStorage.setItem("twiggy_city", res.user.city);
      sessionStorage.setItem("twiggy_area", state.selectedArea);
      sessionStorage.setItem("twiggy_address", res.user.address);
      sessionStorage.setItem("twiggy_lat", String(res.user.lat));
      sessionStorage.setItem("twiggy_lng", String(res.user.lng));
      syncCityLabels(res.user.city);
      renderGenieSafetyTags();
      populateProfileForm();
      populatePreferencesForm();
      if (state.view === "profile") loadSavedAddresses();
      closeCityModal();
      await Promise.all([
        loadRecommendations(),
        state.view === "explore" ? loadExplore() : Promise.resolve(),
      ]);
      toast(
        clearIncompatibleCart
          ? `Cart cleared and delivery switched to ${res.user.city}.`
          : `Delivery location updated to ${res.user.city}.`,
        "success"
      );
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.data?.error_code === "INCOMPATIBLE_CART_CITY") {
        $("#city-cart-warning-text").textContent = err.message;
        warnEl.classList.remove("hidden");
        state.cityModalPendingClear = true;
      } else {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    } finally {
      applyBtn.disabled = false;
    }
  }

