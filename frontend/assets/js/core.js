// Twiggy Genie: core. Shares global scope; load order is set in index.html.
/* Twiggy Genie — Frontend SPA Controller */

  const KNOWN_CITIES = [
    "Hyderabad", "Warangal", "Kollapur", "Vijayawada", "Guntur",
    "Visakhapatnam", "Tirupati", "Kurnool",
    "Bengaluru", "Chennai", "Mumbai", "Delhi", "Pune",
  ];

  function sanitizeCity(raw, citiesList = KNOWN_CITIES) {
    const clean = String(raw || "").trim();
    if (!clean || clean === "null" || clean === "undefined") return "Bengaluru";
    const list = Array.isArray(citiesList) && citiesList.length ? citiesList : KNOWN_CITIES;
    const match = list.find((c) => c.toLowerCase() === clean.toLowerCase());
    if (match) return match;
    try { localStorage.removeItem("twiggy_city"); } catch {}
    return "Bengaluru";
  }

  function readStoredCoord(key, minVal, maxVal) {
    try {
      const raw = sessionStorage.getItem(key);
      if (raw == null) return null;
      const clean = String(raw).trim();
      if (!clean || clean === "null" || clean === "undefined") return null;
      const num = Number(clean);
      if (!Number.isFinite(num) || num < minVal || num > maxVal) return null;
      return num;
    } catch {
      return null;
    }
  }

  const state = {
    token: sessionStorage.getItem("twiggy_token") || null,
    user: null,
    meta: {
      cities: [...KNOWN_CITIES],
      city_states: {},
      cuisines: [],
      categories: [],
      allergens: [],
      gemini_configured: false,
      high_value_threshold: 2000,
    },
    view: "home",
    exploreMode: "restaurants",
    filters: {
      cuisine: "",
      diet: "",
      maxPrice: "",
      minRating: "",
      spice: "",
      maxEta: "",
      openOnly: true,
    },
    heroSuggestTimer: null,
    heroSuggestSeq: 0,
    cart: null,
    pendingPreview: null,
    currentMenuRest: null,
    currentSessionId: null,
    ttsEnabled: false,
    voiceEnabled: true,
    voiceLang: "en-IN",
    recognition: null,
    isRecording: false,
    orderEventSource: null,
    activeGroupCode: null,
    trackedOrderId: null,
    selectedCity: sanitizeCity(localStorage.getItem("twiggy_city")),
    selectedArea: (sessionStorage.getItem("twiggy_area") || "").trim(),
    selectedAddress: (sessionStorage.getItem("twiggy_address") || "").trim(),
    selectedLat: readStoredCoord("twiggy_lat", -90, 90),
    selectedLng: readStoredCoord("twiggy_lng", -180, 180),
    cityModalDraft: null,
    cityModalDraftArea: "",
    cityModalDraftLat: null,
    cityModalDraftLng: null,
    cityModalPendingClear: false,
    locSearchTimer: null,
    locSearchSeq: 0,
    checkoutInstructions: "",
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function formatINR(val) {
    const n = Number(val || 0);
    return `₹${n.toFixed(n % 1 === 0 ? 0 : 2)}`;
  }

  function spiceLabel(level) {
    const n = Number(level || 0);
    if (n <= 1) return "Mild";
    if (n === 2) return "Light";
    if (n === 3) return "Medium";
    if (n === 4) return "Spicy";
    return "Fiery";
  }

  function dietBadge(vegType, jainFriendly) {
    if (jainFriendly) return `<span class="badge jain">Jain · Veg</span>`;
    if (vegType === "veg") return `<span class="badge veg">Veg</span>`;
    if (vegType === "egg") return `<span class="badge egg">Egg</span>`;
    return `<span class="badge nonveg">Non-veg</span>`;
  }

  function toast(msg, type = "info") {
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    $("#toast-container").replaceChildren(el);
    setTimeout(() => el.remove(), 3800);
  }

  function renderSimpleMarkdown(text) {
    // Escape first to prevent XSS, then apply minimal bold/italic/code/bullet formatting
    return esc(text)
      .replace(/^(\s*)-\s+/gm, "$1• ")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^\*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\n/g, "<br/>");
  }

  let welcome = null;
  let authEpoch = 0;
  let chatEpoch = 0;
  let sessionListEpoch = 0;
  let chatController = null;
  localStorage.removeItem("twiggy_token");
  function endConversation(resetAccount=true) {
    state.voice?.end(false);
    strip.hidden=true;
    strip.textContent=hello.textContent="";
    lastCards="";
    chatLocale="en";
    if(resetAccount) dishCache.clear();
    document.querySelectorAll("dialog.dish-detail").forEach(d=>d.close());
    chatEpoch++;
    sessionListEpoch++;
    chatController?.abort();
    chatController = null;
    state.currentSessionId = null;
    $("#chat-input").value = "";
    $("#chat-send-btn").disabled = false;
    sessionStorage.removeItem("twiggy_chat");
    if (welcome) $("#chat-messages").replaceChildren(welcome.cloneNode(true));
    else $("#chat-messages").replaceChildren();
    $("#chat-session-list").replaceChildren();
    window.speechSynthesis?.cancel();
  }

  async function api(path, options = {}) {
    const epoch = authEpoch;
    const areaKey = JSON.stringify([currentActiveCity(),currentGuestCoords(),state.user?.id]);
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (state.token) {
      headers.Authorization = `Bearer ${state.token}`;
    }
    const resp = await fetch(path, { ...options, headers, signal: options.signal || AbortSignal.timeout(20000) });
    const data = await resp.json().catch(() => null);
    if (epoch !== authEpoch || (path.startsWith("/api/") && /^\/api\/(dishes|restaurants|recommendations|search)/.test(path) && areaKey !== JSON.stringify([currentActiveCity(),currentGuestCoords(),state.user?.id]))) throw new DOMException("Account changed", "AbortError");
    if (!data) throw new Error("The service returned an unreadable response. Please retry.");
    if (resp.status === 401 && state.token && !path.endsWith("/login")) {
      handleLogout(false);
      throw new Error("Session expired. Please sign in again.");
    }
    if (!resp.ok) {
      const msg = data.message || (Array.isArray(data.detail) ? data.detail.map(d => d.msg).join(" · ") : data.detail) || `Request failed (${resp.status})`;
      const err = new Error(msg);
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

