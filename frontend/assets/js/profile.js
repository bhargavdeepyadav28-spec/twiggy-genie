// Twiggy Genie: profile. Shares global scope; load order is set in index.html.
  // --- My Profile, Saved Addresses, Preferences & Developer / MCP Page ---

  function populateProfileForm() {
    if (!state.user) {
      if ($("#prof-name")) $("#prof-name").value = "";
      if ($("#prof-email")) $("#prof-email").value = "";
      if ($("#prof-address")) $("#prof-address").value = "";
      syncCityLabels(currentActiveCity());
      return;
    }
    if ($("#prof-name")) $("#prof-name").value = state.user.name;
    if ($("#prof-email")) $("#prof-email").value = state.user.email;
    if ($("#prof-address")) $("#prof-address").value = state.user.address;
    syncCityLabels(state.user.city);
  }

  function populatePreferencesForm() {
    if (!state.user) return;
    if ($("#pref-diet")) $("#pref-diet").value = state.user.diet;
    if ($("#pref-budget")) $("#pref-budget").value = state.user.default_budget;
    const set = new Set(state.user.allergens || []);
    $$('input[name="prof-allergen"]').forEach((cb) => {
      cb.checked = set.has(cb.value);
    });
    if ($("#pref-language")) $("#pref-language").value = state.user.language || "en";
    if ($("#pref-voice-lang")) $("#pref-voice-lang").value = state.user.voice_lang || "en-IN";
    if ($("#pref-voice-enabled")) $("#pref-voice-enabled").checked = state.user.voice_enabled !== false;
    if ($("#pref-voice-tts")) $("#pref-voice-tts").checked = Boolean(state.user.voice_tts);
  }

  async function handleSaveProfileInfo(e) {
    if (e) e.preventDefault();
    if (!requireAuth()) return;
    const payload = {
      name: $("#prof-name").value.trim(),
      address: $("#prof-address").value.trim(),
    };
    try {
      const res = await api("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.user = res.user;
      if (res.cart) {
        state.cart = res.cart;
        $("#cart-badge").textContent = String(res.cart.item_count || 0);
      }
      state.pendingPreview = null;
      updateAuthUI();
      populateProfileForm();
      toast("Profile saved.", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  async function handleChangePassword(e) {
    if (e) e.preventDefault();
    if (!requireAuth()) return;
    const current_password = $("#pw-current").value;
    const new_password = $("#pw-new").value;
    try {
      await api("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password, new_password }),
      });
      $("#change-password-form").reset();
      toast("Password updated securely.", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  function setAddrLabelPill(label) {
    const val = ["Home", "Work", "Hostel", "Other"].includes(label) ? label : "Other";
    if ($("#addr-label")) $("#addr-label").value = val;
    $$(".addr-label-pill").forEach((b) =>
      b.classList.toggle("active", b.dataset.addrLabel === val)
    );
  }

  function syncAddressFormCityState() {
    const citySel = $("#addr-city");
    const stInput = $("#addr-state");
    if (!citySel) return;
    if (!citySel.value) citySel.value = currentActiveCity();
    if (stInput) {
      stInput.value = stateForCity(citySel.value) || stInput.value || "";
    }
    const nameInput = $("#addr-full-name");
    if (nameInput && !nameInput.value && state.user?.name && !$("#addr-edit-id")?.value) {
      nameInput.value = state.user.name;
    }
  }

  let addressRequest=0, cityRequest=0;
  function resetAddressForm() {
    addressRequest++;
    const form = $("#full-address-form");
    if (form) form.reset();
    if ($("#addr-edit-id")) $("#addr-edit-id").value = "";
    if ($("#addr-lat")) $("#addr-lat").value = "";
    if ($("#addr-lng")) $("#addr-lng").value = "";
    if ($("#addr-form-heading")) $("#addr-form-heading").textContent = "Add new address";
    if ($("#addr-submit-btn")) $("#addr-submit-btn").textContent = "Save address";
    $("#addr-cancel-edit-btn")?.classList.add("hidden");
    $("#addr-form-error")?.classList.add("hidden");
    $("#addr-gps-status")?.classList.add("hidden");
    setAddrLabelPill("Home");
    syncAddressFormCityState();
  }

  function startEditSavedAddress(addr) {
    if (!addr) return;
    if ($("#addr-edit-id")) $("#addr-edit-id").value = addr.id;
    if ($("#addr-form-heading")) $("#addr-form-heading").textContent = `Edit ${addr.label} address`;
    if ($("#addr-submit-btn")) $("#addr-submit-btn").textContent = "Update address";
    $("#addr-cancel-edit-btn")?.classList.remove("hidden");
    $("#addr-form-error")?.classList.add("hidden");
    setAddrLabelPill(addr.label);
    if ($("#addr-full-name")) $("#addr-full-name").value = addr.full_name || state.user?.name || "";
    if ($("#addr-mobile")) $("#addr-mobile").value = addr.mobile || "";
    if ($("#addr-house-no")) $("#addr-house-no").value = addr.house_no || "";
    if ($("#addr-building")) $("#addr-building").value = addr.building || "";
    if ($("#addr-street")) $("#addr-street").value = addr.street_locality || addr.address || "";
    if ($("#addr-landmark")) $("#addr-landmark").value = addr.landmark || "";
    if ($("#addr-city")) $("#addr-city").value = addr.city || currentActiveCity();
    if ($("#addr-state")) $("#addr-state").value = addr.state || stateForCity(addr.city) || "";
    if ($("#addr-pincode")) $("#addr-pincode").value = addr.pincode || "";
    if ($("#addr-instructions")) $("#addr-instructions").value = addr.instructions || "";
    if ($("#addr-lat")) $("#addr-lat").value = addr.lat != null ? String(addr.lat) : "";
    if ($("#addr-lng")) $("#addr-lng").value = addr.lng != null ? String(addr.lng) : "";
    if ($("#addr-is-default")) $("#addr-is-default").checked = Boolean(addr.is_default);
    $("#full-address-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function handleAddrGpsAutofill() {
    const attempt=++addressRequest, owner=authEpoch;
    const snapshot=()=>["addr-edit-id","addr-street","addr-city","addr-pincode"].map(id=>document.getElementById(id)?.value).join("|");
    const before=snapshot();
    const current=()=>owner===authEpoch && attempt===addressRequest && snapshot()===before;
    const status = $("#addr-gps-status");
    const show = (msg, isErr = false) => {
      if (!status || !current()) return;
      status.textContent = msg;
      status.classList.remove("hidden");
      status.style.color = isErr ? "var(--danger)" : "var(--text-secondary)";
    };
    if (!isGeolocationAllowedOrigin()) {
      show("Browser GPS works on localhost or HTTPS. Please enter your address manually.", true);
      return;
    }
    if (!("geolocation" in navigator)) {
      show("Geolocation is unavailable in this browser. Please enter your address manually.", true);
      return;
    }
    show("Detecting your current location…");
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          const geo = await api("/api/location/reverse-geocode", {
            method: "POST",
            body: JSON.stringify({
              lat: Number(pos.coords.latitude),
              lng: Number(pos.coords.longitude),
            }),
          });
          if(!current())return;
          if (!geo.supported) {
            show(geo.message || "Service unavailable at your location.", true);
            return;
          }
          if ($("#addr-city")) $("#addr-city").value = geo.city;
          if ($("#addr-state")) $("#addr-state").value = geo.state || stateForCity(geo.city) || "";
          if ($("#addr-street")) $("#addr-street").value = geo.area || geo.address || "";
          if ($("#addr-pincode")) $("#addr-pincode").value = geo.pincode || "";
          if ($("#addr-lat")) $("#addr-lat").value = String(geo.lat);
          if ($("#addr-lng")) $("#addr-lng").value = String(geo.lng);
          if(status)status.textContent="GPS ±"+Math.round(pos.coords.accuracy)+" m · "+`Detected ${geo.area}, ${geo.city}${geo.pincode ? ` (${geo.pincode})` : ""}. Please verify house/flat number before saving.`;
        } catch (err) {
      if (err.name === "AbortError") return;
          show(err.message || "Could not identify address from coordinates.", true);
        }
      },
      (err) => {
        const msg =
          err.code === 1
            ? "Location permission denied. Please enter your address manually."
            : err.code === 3
            ? "Location request timed out. Please try again or enter manually."
            : "Could not determine your GPS position. Please enter manually.";
        show(msg, true);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  }

  async function loadSavedAddresses() {
    const box = $("#saved-addresses-list");
    const preview = $("#profile-saved-addresses-preview");
    if (!state.user) {
      if (box) box.innerHTML = `<p class="muted-sm">Sign in to manage saved addresses.</p>`;
      if (preview) preview.innerHTML = `<p class="muted-sm">Sign in to view saved addresses.</p>`;
      return;
    }
    try {
      const res = await api("/api/addresses");
      const list = res.addresses || [];
      if (preview) {
        preview.innerHTML = list.length
          ? list
              .slice(0, 2)
              .map(
                (a) => `
                <div class="saved-address-row ${a.is_default ? "active" : ""}">
                  <div>
                    <strong>${esc(a.label)}</strong> <span class="badge">${esc(a.city)}</span>${a.is_default ? ` <span class="badge veg">Default</span>` : ""}
                    <div class="muted-sm" style="margin-top:2px">${esc(a.address)}</div>
                  </div>
                </div>`
              )
              .join("")
          : `<p class="muted-sm">No saved addresses yet. Click <em>Manage all →</em> to add one.</p>`;
      }
      if (!box) return;
      if (!list.length) {
        box.innerHTML = `<p class="muted-sm">No saved addresses yet. Add Home, Work, or Hostel using the form.</p>`;
        return;
      }
      box.innerHTML = list
        .map((a, idx) => {
          const isActive = a.is_default || (state.user.address === a.address && state.user.city === a.city);
          return `
            <div class="saved-address-card ${isActive ? "active" : ""}">
              <div class="saved-addr-head">
                <div class="tag-row">
                  <span class="badge">${esc(a.label)}</span>
                  <span class="badge">${esc(a.city)}</span>
                  ${a.is_default ? `<span class="badge veg">Default</span>` : ""}
                </div>
                <div class="saved-address-actions">
                  ${a.is_default ? "" : `<button type="button" class="btn btn-outline btn-sm" data-def-addr="${esc(a.id)}">Set Default</button>`}
                  <button type="button" class="btn btn-ghost btn-sm" data-edit-addr-idx="${idx}">Edit</button>
                  <button type="button" class="btn btn-ghost btn-sm" data-del-addr="${esc(a.id)}">Delete</button>
                </div>
              </div>
              ${a.full_name || a.mobile ? `<div class="saved-addr-recipient"><strong>${esc(a.full_name || state.user.name)}</strong>${a.mobile ? ` · ${esc(a.mobile)}` : ""}</div>` : ""}
              <div class="muted-sm" style="margin-top:3px">${esc(a.address)}</div>
              ${a.instructions ? `<div class="saved-addr-note">Note: ${esc(a.instructions)}</div>` : ""}
            </div>`;
        })
        .join("");

      box.querySelectorAll("[data-def-addr]").forEach((btn) =>
        btn.addEventListener("click", () => setDefaultAddress(btn.dataset.defAddr, false))
      );
      box.querySelectorAll("[data-edit-addr-idx]").forEach((btn) =>
        btn.addEventListener("click", () => startEditSavedAddress(list[Number(btn.dataset.editAddrIdx)]))
      );
      box.querySelectorAll("[data-del-addr]").forEach((btn) =>
        btn.addEventListener("click", () => deleteSavedAddress(btn.dataset.delAddr))
      );
    } catch (err) {
      if (err.name === "AbortError") return;
      if (box) box.innerHTML = `<p class="muted-sm">${esc(err.message)}</p>`;
    }
  }

  async function setDefaultAddress(addressId, clearIncompatibleCart = false) {
    if (!requireAuth()) return;
    try {
      const res = await api(`/api/addresses/${encodeURIComponent(addressId)}/default`, {
        method: "POST",
        body: JSON.stringify({ clear_incompatible_cart: clearIncompatibleCart }),
      });
      state.user = res.user;
      if (res.cart) {
        state.cart = res.cart;
        $("#cart-badge").textContent = String(res.cart.item_count || 0);
      }
      state.pendingPreview = null;
      updateAuthUI();
      populateProfileForm();
      loadSavedAddresses();
      loadRecommendations();
      toast(`Default delivery address set to ${res.user.city}.`, "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      if (err.data?.error_code === "INCOMPATIBLE_CART_CITY") {
        if (confirm(err.message)) {
          return setDefaultAddress(addressId, true);
        }
        return;
      }
      toast(err.message, "error");
    }
  }

  async function handleSaveFullAddress(e) {
    if (e) e.preventDefault();
    if (!requireAuth()) return;
    const errEl = $("#addr-form-error");
    if (errEl) errEl.classList.add("hidden");
    const editId = ($("#addr-edit-id")?.value || "").trim();
    const latRaw = ($("#addr-lat")?.value || "").trim();
    const lngRaw = ($("#addr-lng")?.value || "").trim();
    const payload = {
      label: ($("#addr-label")?.value || "Home").trim(),
      full_name: ($("#addr-full-name")?.value || "").trim(),
      mobile: ($("#addr-mobile")?.value || "").trim(),
      house_no: ($("#addr-house-no")?.value || "").trim(),
      building: ($("#addr-building")?.value || "").trim(),
      street_locality: ($("#addr-street")?.value || "").trim(),
      landmark: ($("#addr-landmark")?.value || "").trim(),
      city: $("#addr-city")?.value || currentActiveCity(),
      state: ($("#addr-state")?.value || "").trim(),
      pincode: ($("#addr-pincode")?.value || "").trim(),
      instructions: ($("#addr-instructions")?.value || "").trim(),
      is_default: Boolean($("#addr-is-default")?.checked),
    };
    if (latRaw && lngRaw && Number.isFinite(Number(latRaw)) && Number.isFinite(Number(lngRaw))) {
      payload.lat = Number(latRaw);
      payload.lng = Number(lngRaw);
    } else if (editId) {
      payload.lat = payload.lng = null;
    }
    try {
      const res = editId
        ? await api(`/api/addresses/${encodeURIComponent(editId)}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          })
        : await api("/api/addresses", {
            method: "POST",
            body: JSON.stringify(payload),
          });
      if (res.user) {
        state.pendingPreview = null;
        state.user = res.user;
        updateAuthUI();
        loadRecommendations();
      }
      resetAddressForm();
      await loadSavedAddresses();
      toast(editId ? "Address updated." : "Address saved.", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      if (errEl) {
        errEl.textContent = err.message || "Could not save address.";
        errEl.classList.remove("hidden");
      } else {
        toast(err.message, "error");
      }
    }
  }

  async function deleteSavedAddress(addressId) {
    if (!requireAuth()) return;
    try {
      await api(`/api/addresses/${encodeURIComponent(addressId)}`, { method: "DELETE" });
      if ($("#addr-edit-id")?.value === addressId) resetAddressForm();
      await loadSavedAddresses();
      toast("Address removed.", "info");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  async function loadProfileOrders() {
    const box = $("#profile-orders-list");
    if (!box) return;
    if (!state.user) {
      box.innerHTML = `<p class="muted-sm">Sign in to see your order history.</p>`;
      return;
    }
    try {
      const res = await api("/api/orders");
      const orders = (res.orders || []).slice(0, 6);
      if (!orders.length) {
        box.innerHTML = `<p class="muted-sm">You haven't placed any orders yet.</p>`;
        return;
      }
      box.innerHTML = orders
        .map(
          (o) => `
          <div class="order-card">
            <div>
              <strong>${esc(o.restaurant_name)}</strong> <span class="badge">${esc(o.status)}</span>
              <div class="muted-sm">${esc(o.id)} · ${o.items.length} item(s) · ${formatINR(o.total)}</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" data-track-from-profile="${esc(o.id)}">Track</button>
          </div>`
        )
        .join("");
      box.querySelectorAll("[data-track-from-profile]").forEach((btn) =>
        btn.addEventListener("click", () => {
          state.trackedOrderId = btn.dataset.trackFromProfile;
          switchView("orders");
        })
      );
    } catch (err) {
      if (err.name === "AbortError") return;
      box.innerHTML = `<p class="muted-sm">${esc(err.message)}</p>`;
    }
  }

  async function handleSavePreferences(e) {
    if (e) e.preventDefault();
    if (!requireAuth()) return;
    const allergens = $$('input[name="prof-allergen"]:checked').map((i) => i.value);
    const payload = {
      diet: $("#pref-diet").value,
      default_budget: Number($("#pref-budget").value) || 500,
      allergens,
    };
    try {
      const res = await api("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.user = res.user;
      state.pendingPreview = null;
      updateAuthUI();
      populatePreferencesForm();
      loadRecommendations();
      toast("Preferences saved! Your diet and allergy filters are now active.", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  async function handleSaveVoicePrefs(e) {
    if (e) e.preventDefault();
    if (!requireAuth()) return;
    const payload = {
      language: $("#pref-language").value,
      voice_lang: $("#pref-voice-lang").value,
      voice_enabled: $("#pref-voice-enabled").checked,
      voice_tts: $("#pref-voice-tts").checked,
    };
    try {
      const res = await api("/api/auth/profile", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.user = res.user;
      updateAuthUI();
      populatePreferencesForm();
      toast("Language & voice assistant settings saved.", "success");
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  function renderDeveloperPage() {
    const origin = window.location.origin;
    const mcpUrl = `${origin}/mcp`;
    const evalUrl = `${origin}/api/eval/token`;

    if ($("#mcp-endpoint-url")) $("#mcp-endpoint-url").textContent = mcpUrl;
    if ($("#dev-mcp-url")) $("#dev-mcp-url").textContent = mcpUrl;
    if ($("#dev-mcp-url-inline")) $("#dev-mcp-url-inline").textContent = mcpUrl;
    if ($("#dev-eval-curl")) {
      $("#dev-eval-curl").textContent = `curl -X POST ${evalUrl} \\\n  -H "Content-Type: application/json" \\\n  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;
    }
    if ($("#dev-inspector-cmd")) {
      $("#dev-inspector-cmd").textContent = `npx -y @modelcontextprotocol/inspector --cli ${mcpUrl} \\\n  --transport http \\\n  --header "Authorization: Bearer <TOKEN>" \\\n  --method tools/list`;
    }
    if ($("#dev-python-snippet")) {
      $("#dev-python-snippet").textContent = `import httpx\nfrom mcp import ClientSession\nfrom mcp.client.streamable_http import streamable_http_client\n\nheaders = {"Authorization": "Bearer <TOKEN>"}\nasync with httpx.AsyncClient(headers=headers) as client:\n    async with streamable_http_client("${mcpUrl}", http_client=client) as (r, w, _):\n        async with ClientSession(r, w) as session:\n            await session.initialize()\n            tools = await session.list_tools()`;
    }

    // Load live dataset stats exclusively on Developer page
    api("/api/health")
      .then((h) => {
        const ds = h.dataset || {};
        if ($("#dev-stat-rests")) {
          $("#dev-stat-rests").textContent = String(ds.total_restaurants ?? ds.restaurants ?? "—");
        }
        if ($("#dev-stat-dishes")) {
          $("#dev-stat-dishes").textContent = String(ds.total_dishes ?? ds.dishes ?? "—");
        }
        if ($("#dev-stat-cats")) {
          const catCount = state.meta?.categories_count || (state.meta?.categories || []).length || 28;
          $("#dev-stat-cats").textContent = String(catCount);
        }
        if ($("#dev-stat-cities")) {
          $("#dev-stat-cities").textContent = String(h.supported_cities_count || (state.meta?.cities || []).length || 13);
        }
        if ($("#dev-stat-inj")) {
          $("#dev-stat-inj").textContent = String(ds.injections_flagged ?? 0);
        }
      })
      .catch(() => {});
  }

  async function loadSecurityAudit() {
    const box = $("#security-audit-list");
    if (!box) return;
    if (!state.user) {
      box.innerHTML = `<p class="muted-sm">Sign in to inspect your security events.</p>`;
      return;
    }
    try {
      const res = await api("/api/security/audit");
      if (!res.events.length) {
        box.innerHTML = `<p class="muted-sm">No guardrail blocks logged yet.</p>`;
        return;
      }
      box.innerHTML = res.events
        .slice(0, 20)
        .map(
          (ev) => `
          <div class="audit-item">
            <strong>${esc(ev.event_type)}</strong> <span class="badge">${esc(ev.severity)}</span>
            <div class="muted-sm" style="font-size:0.75rem">${esc(JSON.stringify(ev.detail))}</div>
          </div>`
        )
        .join("");
    } catch {
      box.innerHTML = `<p class="muted-sm">Could not load audit log.</p>`;
    }
  }

  async function loadMcpToolsCatalog() {
    const grid = $("#mcp-tools-grid");
    if (!grid) return;
    try {
      const res = await api("/api/mcp/tools");
      if ($("#dev-tool-count")) $("#dev-tool-count").textContent = String(res.tools.length);
      grid.innerHTML = res.tools
        .map(
          (t) => `
          <div class="mcp-tool-card">
            <code>${esc(t.name)}</code>
            <p>${esc(t.description)}</p>
            ${
              t.input_schema
                ? `<details><summary>Input schema</summary><pre>${esc(JSON.stringify(t.input_schema, null, 2))}</pre></details>`
                : ""
            }
          </div>`
        )
        .join("");
    } catch {
      grid.innerHTML = `<p class="muted-sm">Could not load MCP tool catalog.</p>`;
    }
  }

