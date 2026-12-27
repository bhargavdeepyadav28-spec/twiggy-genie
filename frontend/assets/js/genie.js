// Twiggy Genie: genie. Shares global scope; load order is set in index.html.
  // --- Genie AI Chat (SSE Streaming + Tool Traces + Voice) ---

  async function loadChatSessions() {
    const request = ++sessionListEpoch;
    const list = $("#chat-session-list");
    if (!state.user) {
      list.innerHTML = `<p class="muted-sm">Sign in to keep multi-turn chat history.</p>`;
      return;
    }
    try {
      const res = await api("/api/genie/sessions");
      if (request !== sessionListEpoch) return;
      if (!res.sessions.length) {
        list.innerHTML = `<p class="muted-sm">No saved threads yet.</p>`;
        return;
      }
      list.innerHTML = res.sessions
        .map(
          (s) =>
            `<button class="session-item ${s.id === state.currentSessionId ? "active" : ""}" data-sid="${esc(s.id)}">${esc(s.title)}</button>`
        )
        .join("");
      list.querySelectorAll("[data-sid]").forEach((btn) =>
        btn.addEventListener("click", () => loadChatMessages(btn.dataset.sid))
      );
    } catch {
      list.innerHTML = `<p class="muted-sm">Unable to load threads.</p>`;
    }
  }

  async function loadChatMessages(sessionId) {
    stopGenieTracking();
    chatController?.abort();
    chatController = null;
    $("#chat-send-btn").disabled = false;
    const epoch = ++chatEpoch;
    state.currentSessionId = sessionId;
    const box = $("#chat-messages");
    try {
      const res = await api(`/api/genie/sessions/${encodeURIComponent(sessionId)}`);
      if (epoch !== chatEpoch) return;
      box.innerHTML = "";
      sessionStorage.setItem("twiggy_chat", state.user.id + "/" + sessionId);
      const msgs = res.messages || [];
      msgs.forEach((m, idx) => {
        const meta = m.metadata || {};
        const prev = meta.preview || null;
        const ord = meta.order || null;
        // Any preview appearing before a placed order in the thread is already consumed/disabled
        const hasLaterOrder =
          Boolean(prev) &&
          msgs.slice(idx + 1).some((later) => Boolean(later.metadata && later.metadata.order));
        if(m.role==="user")rememberLanguage(m.content);
        appendMessageEl(m.role, m.content, m.tool_events || [], prev, ord, hasLaterOrder);
        if (m.role === "assistant") appendDishChoices(box.lastElementChild, meta.selection);
      });
      loadChatSessions();
      box.scrollTop = box.scrollHeight;
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    }
  }

  function appendMessageEl(role, text, toolEvents = [], preview = null, order = null, previewConfirmed = false) {
    const box = $("#chat-messages");
    box.querySelector(".chat-welcome")?.remove();
    const wrap = document.createElement("div");
    wrap.className = `msg ${role}`;
    if (role === "user") {
      wrap.textContent = text;
    } else {
      const hasOrder = Boolean(order && order.id);
      const bodyHtml = hasOrder ? renderToolTraceHtml(toolEvents) : renderGenieAnswer(text,toolEvents,preview);
      wrap.innerHTML = `${bodyHtml}${
        preview && !hasOrder ? renderPreviewCardHtml(preview, previewConfirmed) : ""
      }${hasOrder ? renderOrderSuccessCardHtml(order) : ""}`;
      if (preview && !hasOrder && !previewConfirmed) wirePreviewCardButtons(wrap, preview);
      if (hasOrder) wireOrderSuccessButtons(wrap, order);
    }
    box.appendChild(wrap);
    box.scrollTop = box.scrollHeight;
    return wrap;
  }

  function missingOrder(events) {
    const last=events?.at(-1);
    return last?.tool==="track_order" && last.result?.error_code==="ORDER_NOT_FOUND";
  }

  function renderGenieAnswer(text,events,preview){
    if(!preview && missingOrder(events)){
      const specific=Boolean(events.at(-1).args?.order_id);
      return `<section class="order-guide">
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h16l1 13H3L4 8Zm5 1V6a3 3 0 0 1 6 0v3M9 14q3 4 6 0"/></svg>
        <div><h3>${specific?"Order not found":"No orders yet"}</h3>
        <p>${specific?"Check the order number or choose an order from your history.":"Once you place your first order, you can track it here."}</p>
        <button type="button" class="btn btn-primary btn-sm" data-order-guide="${specific?'orders':'browse'}">${specific?'View my orders':'Browse food'} <span aria-hidden="true">→</span></button></div>
      </section>`;
    }
    return renderToolTraceHtml(events)+'<div class="msg-text">'+renderSimpleMarkdown(text)+'</div>';
  }

  function renderToolTraceHtml(events) {
    if(!events?.length || missingOrder(events)) return "";
    const labels={get_my_profile:"Preferences",search_restaurants:"Restaurant search",
      get_menu:"Restaurant menu",search_dishes:"Dish search",add_to_cart:"Add to cart",
      update_cart_item:"Quantity change",remove_from_cart:"Remove item",replace_cart_item:"Dish swap",
      clear_cart:"Clear cart",view_cart:"Cart review",preview_order:"Checkout review",
      place_order:"Order placement",track_order:"Order tracking",cancel_order:"Cancellation"};
    const rows=events.map(e=>{
      const r=e.result||{};
      const detail=r.ok===false?"Needs attention":Number.isInteger(r.dishes_found)?r.dishes_found+" dishes":
        Number.isInteger(r.restaurants_found)?r.restaurants_found+" restaurants":"Done";
      const name=Object.hasOwn(labels,e.tool)?labels[e.tool]:"Request";
      return `<div class="tool-step"><span>${name}</span><span>${detail}</span></div>`;
    }).join("");
    return `<details class="tool-trace"><summary>Genie activity · ${events.length} step${events.length===1?"":"s"}</summary><div class="tool-trace-body">${rows}</div></details>`;
  }

  document.addEventListener("click",e=>{
    const action=e.target.closest("[data-order-guide]")?.dataset.orderGuide;
    if(action==="orders")switchView("orders");
    if(action==="browse"){
      resetFilterState();
      $("#explore-query").value="";
      setExploreMode("dishes");
      switchView("explore");
    }
  });

  function renderPreviewCardHtml(prev, confirmed = false) {
    if (!prev || !prev.confirmation_id) return "";
    const items = (prev.items || [])
      .map(
        (i) =>
          `<div class="preview-line"><span>${i.quantity}× ${esc(i.name)}</span><span>${formatINR(i.line_total)}</span></div>`
      )
      .join("");
    const hv = Boolean(prev.requires_extra_confirmation);
    return `
      <div class="preview-card${confirmed ? " confirmed" : ""}" data-cid="${esc(prev.confirmation_id)}">
        <h4>${confirmed ? "Order preview confirmed" : "Confirm order preview"}</h4>
        <div class="preview-items">${items}</div>
        <div class="preview-line"><span class="muted-sm">Subtotal</span><span>${formatINR(prev.subtotal)}</span></div>
        <div class="preview-line"><span class="muted-sm">Delivery · GST</span><span>${formatINR(prev.delivery_fee)} · ${formatINR(prev.tax)}</span></div>
        <div class="preview-line preview-total"><span>Total (${prev.eta_minutes || 0} min ETA)</span><span>${formatINR(prev.total_amount)}</span></div>
        <p class="muted-sm" style="margin-top:4px">${esc(prev.delivery_address || "")}</p>
        ${hv && !confirmed ? `<div class="high-value-warning">Above ₹2,000 — requires explicit high-value confirmation.</div>` : ""}
        <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">
          <button class="btn btn-primary btn-sm" type="button" data-confirm-prev="${esc(prev.confirmation_id)}" data-hv="${hv ? "1" : "0"}" ${confirmed ? "disabled" : ""}>
            ${confirmed ? "Order placed ✓" : hv ? "Confirm High-Value Order" : "Confirm & Place Order"}
          </button>
          <button class="btn btn-outline btn-sm" type="button" data-edit-cart="1" ${confirmed ? "disabled" : ""}>Open Cart</button>
        </div>
      </div>`;
  }

  function renderOrderSuccessCardHtml(order) {
    if (!order || !order.id) return "";
    const items = (order.items || [])
      .map(
        (i) =>
          `<div class="preview-line"><span>${i.quantity}× ${esc(i.dish_name || i.name)}</span><span>${formatINR(i.line_total)}</span></div>`
      )
      .join("");
    const statusLabel = String(order.status || "PLACED").replaceAll("_", " ");
    return `
      <div class="order-success-card" data-order-id="${esc(order.id)}" data-stage="${esc(order.status)}">
        ${order.tracking && order.status !== "CANCELLED" ? `<progress aria-label="Order progress" style="width:100%" max="5" value="${1+["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"].indexOf(order.status)}"></progress>` : ""}
        ${order.can_cancel ? `<button type="button" class="btn btn-outline btn-sm" data-chat-say="cancel order ${esc(order.id)}">Cancel order</button>` : ""}
        <div class="order-success-head">
          <div class="success-icon-circle" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">
              <path class="success-check-path" d="M5 13l4.5 4.5L19 7" />
            </svg>
          </div>
          <div>
            <div class="order-success-title">${order.tracking ? "Order " + esc(statusLabel.toLowerCase()) : "Order Confirmed!"}</div>
            <div class="order-success-sub">${["CANCELLED","DELIVERED"].includes(order.status) ? "Tracking complete" : "Live tracking"}</div>
          </div>
        </div>
        <div class="order-success-meta">
          <div>
            <span class="order-meta-label">Order ID</span>
            <code>${esc(order.id)}</code>
          </div>
          <div>
            <span class="order-meta-label">Restaurant</span>
            <strong>${esc(order.restaurant_name || "")}</strong>
          </div>
          <div>
            <span class="order-meta-label">Delivery</span>
            <strong>${["CANCELLED","DELIVERED"].includes(order.status) ? esc(statusLabel) : Number(order.remaining_minutes ?? order.eta_minutes ?? 0) + " min ETA"}</strong>
          </div>
          <div>
            <span class="order-meta-label">Order total</span>
            <strong>${formatINR(order.total_amount)}</strong>
          </div>
        </div>
        <div class="order-success-items">${items}</div>
        <div class="order-success-totals">
          <div class="preview-line"><span class="muted-sm">Subtotal</span><span>${formatINR(order.subtotal)}</span></div>
          <div class="preview-line"><span class="muted-sm">Delivery · GST</span><span>${formatINR(order.delivery_fee)} · ${formatINR(order.tax)}</span></div>
          <div class="preview-line preview-total"><span>Total Amount</span><span>${formatINR(order.total_amount)}</span></div>
        </div>
        <p class="order-success-address"><strong>Delivering to:</strong> ${esc(order.delivery_address || "")}</p>
        <div class="order-success-actions">
          <button class="btn btn-primary btn-sm" type="button" data-track-order-id="${esc(order.id)}">Track Order</button>
          <button class="btn btn-outline btn-sm" type="button" data-view-all-orders="1">Order History</button>
        </div>
      </div>`;
  }

  function wireOrderSuccessButtons(container, order) {
    container.querySelector("[data-track-order-id]")?.addEventListener("click", () => {
      state.trackedOrderId = order.id;
      $("#cart-drawer-backdrop")?.classList.add("hidden");
      switchView("orders");
    });
    container.querySelector("[data-view-all-orders]")?.addEventListener("click", () => {
      $("#cart-drawer-backdrop")?.classList.add("hidden");
      switchView("orders");
    });
  }

  function disableAllPreviewConfirmButtons() {
    $$(".preview-card").forEach((card) => {
      card.classList.add("confirmed");
      const h = card.querySelector("h4");
      if (h) h.textContent = "Order preview confirmed";
      card.querySelector(".high-value-warning")?.remove();
      const btn = card.querySelector("[data-confirm-prev]");
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Order placed ✓";
      }
      const editBtn = card.querySelector("[data-edit-cart]");
      if (editBtn) editBtn.disabled = true;
    });
  }

  function wirePreviewCardButtons(container, preview) {
    const confirmBtn = container.querySelector("[data-confirm-prev]");
    if (confirmBtn && preview && !confirmBtn.disabled) {
      confirmBtn.addEventListener("click", async () => {
        const hv = confirmBtn.dataset.hv === "1";
        confirmBtn.disabled = true;
        confirmBtn.textContent = "Placing order…";
        await sendGenieMessage(
          hv ? "Yes, confirm high-value order" : "Yes, confirm my order",
          { confirmation_id: preview.confirmation_id, confirm_pending: true, confirm_high_value: hv }
        );
      });
    }
    container.querySelector("[data-edit-cart]")?.addEventListener("click", openCartDrawer);
  }

  async function sendGenieMessage(text, opts = {}) {
    if (state.voice) { state.voice.end(true); return; }
    if (!requireAuth("Sign in to chat with Genie.")) return;
    const clean = text.trim();
    if (!clean || chatController) return;
    rememberLanguage(clean);
    const epoch = ++chatEpoch;
    chatController = new AbortController();
    $("#chat-input").value = "";
    $("#chat-send-btn").disabled = true;

    appendMessageEl("user", clean);
    const assistantWrap = appendMessageEl("assistant", "Thinking…", []);
    const traceEvents = [];
    let streamedText = "";
    let previewObj = null;

    try {
      const resp = await fetch("/api/genie/chat/stream", {
        signal: chatController.signal,
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${state.token}`,
        },
        body: JSON.stringify({
          message: clean,
          session_id: state.currentSessionId,
          confirmation_id: opts.confirmation_id,
          confirm_pending: Boolean(opts.confirm_pending),
          confirm_high_value: Boolean(opts.confirm_high_value),
        }),
      });
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || errData.message || `Error ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (epoch !== chatEpoch) return;
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";

        for (const chunk of parts) {
          const lines = chunk.split("\n");
          const evLine = lines.find((l) => l.startsWith("event:"));
          const dataLine = lines.find((l) => l.startsWith("data:"));
          if (!dataLine) continue;
          const etype = evLine ? evLine.slice(6).trim() : "message";
          const payload = JSON.parse(dataLine.slice(5).trim());

          if (etype === "session") {
            state.currentSessionId = payload.session_id;
            sessionStorage.setItem("twiggy_chat", state.user.id + "/" + payload.session_id);
          } else if (etype === "tool_event") {
            traceEvents.push(payload.event);
            assistantWrap.innerHTML = `${renderToolTraceHtml(traceEvents)}<div class="msg-text">${renderSimpleMarkdown(streamedText || "Finding the best options for you…")}</div>`;
          } else if (etype === "token") {
            streamedText += payload.text;
            assistantWrap.innerHTML = `${renderToolTraceHtml(traceEvents)}<div class="msg-text">${renderSimpleMarkdown(streamedText)}</div>`;
          } else if (etype === "preview") {
            previewObj = payload.preview;
          } else if (etype === "done") {
            const finalText = payload.reply || streamedText;
            const finalTools = payload.tool_events || traceEvents;
            const finalPrev = payload.preview || previewObj;
            const finalOrder = payload.order && payload.order.id ? payload.order : null;
            if (finalOrder) {
              // Disable all earlier preview confirm buttons in chat immediately to prevent duplicate orders
              disableAllPreviewConfirmButtons();
              state.pendingPreview = null;
              state.trackedOrderId = finalOrder.id;
              assistantWrap.innerHTML = `${renderToolTraceHtml(finalTools)}${renderOrderSuccessCardHtml(finalOrder)}`;
              wireOrderSuccessButtons(assistantWrap, finalOrder);
              if (!finalOrder.tracking) toast(`Order ${finalOrder.id} placed!`, "success");
            } else {
              assistantWrap.innerHTML = `${renderGenieAnswer(finalText,finalTools,finalPrev)}${
                finalPrev ? renderPreviewCardHtml(finalPrev) : ""
              }`;
              wirePreviewCardButtons(assistantWrap, finalPrev);
              appendDishChoices(assistantWrap, missingOrder(finalTools) ? null : payload.selection);
            if (payload.actions?.length) assistantWrap.insertAdjacentHTML("beforeend", `<div class="quick-replies">${payload.actions.map(q => `<button type="button" data-chat-say="${q}">${q}</button>`).join("")}</div>`);
            }
            if (payload.metadata?.gemini_error) {
              updateLlmModeBadge(false, payload.metadata.gemini_error);
            } else { updateLlmModeBadge(payload.metadata?.llm_provider === "gemini"); }
            if (state.ttsEnabled && "speechSynthesis" in window) {
              const plain = finalText.replace(/\*\*/g, "").replace(/`/g, "");
              const utt = new SpeechSynthesisUtterance(plain);
              utt.lang = chatLocale==="te"?"te-IN":chatLocale==="hi"?"hi-IN":state.voiceLang || "en-IN";
              window.speechSynthesis.speak(utt);
            }
          } else if (etype === "error") {
            assistantWrap.innerHTML = `<div class="msg-text">${esc(payload.message || "Something went wrong.")}</div>`;
          }
          $("#chat-messages").scrollTop = $("#chat-messages").scrollHeight;
        }
      }
      if (epoch !== chatEpoch) return;
      if (traceEvents.some(e => ["add_to_cart","update_cart_item","replace_cart_item","remove_from_cart","clear_cart","place_order"].includes(e.tool))) {
        state.pendingPreview = null;
        await refreshCart();
      }
      if (state.view === "orders") await loadOrders();
      await loadChatSessions();
    } catch (err) {
      if (err.name === "AbortError") return;
      if (epoch !== chatEpoch) return;
      assistantWrap.innerHTML = `<div class="msg-text">Error: ${esc(err.message)}</div>`;
      toast(err.message, "error");
    } finally {
      if (epoch === chatEpoch) {
        chatController = null;
        $("#chat-send-btn").disabled = false;
      }
    }
  }

  fetch("/api/stt/config").then((r) => r.json()).then((r) => {
    state.sttMode = r.mode;
    if (r.mode === "whisper") $("#chat-form")?.insertAdjacentHTML("beforebegin", `<select id="stt-mode" aria-label="Speech recognition mode">${r.mode === "whisper" ? '<option value="whisper">Whisper</option>' : ""}<option value="browser">Browser</option>${r.mode === "whisper" ? "" : "<option disabled>Whisper (not set up)</option>"}</select>`);
    $("#stt-mode")?.addEventListener("change", (e) => (state.sttPref = e.target.value));
  }).catch(() => {});
  async function recordVoice() {
    const input = $("#chat-input"), before = input.value, parts = [];
    let stream, keep = false, seconds = 0, clock, blob;
    const pending={end:()=>{if(state.voice===pending)state.voice=null;}};
    state.voice=pending;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch { if(state.voice!==pending)return; state.voice = null; return toast("Microphone unavailable or blocked. Check browser permissions.", "error"); }
    if(state.voice!==pending || document.hidden){
      pending.end();stream.getTracks().forEach(t=>t.stop());return;
    }
    let rec;
    try { rec=new MediaRecorder(stream); }
    catch { pending.end();stream.getTracks().forEach(t=>t.stop());return toast("Recording unavailable. Choose browser speech or type instead.","error"); }
    const bar = document.createElement("div");
    bar.className = "voice-bar";
    bar.innerHTML = '<span class="voice-wave">' + "<i></i>".repeat(16) + '</span><time>0s</time><select aria-label="Speech language"><option value="">Auto / mixed</option><option value="en">English</option><option value="te">తెలుగు</option><option value="hi">हिन्दी</option></select><button type="button" data-v="stop">Done</button><button type="button" data-v="retry" hidden>Retry</button><button type="button" data-v="cancel">Cancel</button>';
    $("#chat-form").before(bar);
    let audio, frame;
    try {
      audio = new AudioContext();
      const an = audio.createAnalyser(); an.fftSize = 64;
      audio.createMediaStreamSource(stream).connect(an);
      const data = new Uint8Array(32), bars = bar.querySelectorAll("i");
      bar.classList.add("metered");
      (function draw() { an.getByteFrequencyData(data); bars.forEach((x, i) => (x.style.height = 4 + data[i] / 10 + "px")); frame = requestAnimationFrame(draw); })();
    } catch {}
    const controller=new AbortController();
    const close = () => { controller.abort();document.removeEventListener("visibilitychange",hidden);bar.remove(); if(state.voice===session){state.voice=null;input.focus();} };
    const hidden=()=>{if(document.hidden && rec.state==="recording")stop(true);};
    const release = () => { clearInterval(clock); cancelAnimationFrame(frame); audio?.close(); stream.getTracks().forEach((t) => t.stop()); };
    async function send() {
      if(!bar.isConnected)return;
      bar.querySelector('[data-v="retry"]').hidden=true;
      bar.querySelector("time").textContent = "Transcribing…";
      try {
        const out = await api("/api/stt?language=" + bar.querySelector("select").value, { method: "POST", headers: { "Content-Type": blob.type }, body: blob,signal:AbortSignal.any([controller.signal,AbortSignal.timeout(120000)]) });
        if (!bar.isConnected) return;
        if (!out.text) throw new Error("No speech was heard.");
        input.value = (input.value + " " + out.text).trim().slice(0,2000);
        close();
      } catch (err) { if (!bar.querySelector('[data-v="browser"]')) bar.insertAdjacentHTML("beforeend", '<button type="button" data-v="browser">Use browser speech</button>'); bar.querySelector('[data-v="retry"]').hidden = false; bar.querySelector("time").textContent = err.message; }
    }
    const stop = (save) => { keep = save; if (rec.state !== "inactive") rec.stop(); if (!save) close(); };
    rec.ondataavailable = (e) => parts.push(e.data);
    rec.onstop = () => { release(); blob = new Blob(parts, { type: rec.mimeType }); if (keep) send(); };
    bar.addEventListener("click", (e) => {
      const v = e.target.dataset.v;
      if (v === "stop") { e.target.hidden = true; stop(true); }
      if (v === "retry") send();
      if (v === "browser") { close(); state.sttPref = "browser"; const pick = $("#stt-mode"); if (pick) pick.value = "browser"; toggleVoiceInput(); }
      if (v === "cancel") { stop(false); close(); }
    });
    const session={end:stop};
    state.voice=session;
    document.addEventListener("visibilitychange",hidden);
    rec.onerror=()=>{stop(false);toast("Recording failed. Please retry.","error");};
    clock = setInterval(() => { bar.querySelector("time").textContent = ++seconds + "s"; if (seconds >= 120) stop(true); }, 1000);
    try {rec.start();} catch {release();close();toast("Unable to record. Check microphone permissions.","error");}
  }

  // Speech fills the input box only. It is never sent automatically.
  function toggleVoiceInput() {
    if (state.voice) return state.voice.end(true);
    if(!state.voiceEnabled)return toast("Enable voice input in Preferences.","error");
    window.speechSynthesis?.cancel();
    if (state.sttMode === "whisper" && state.sttPref !== "browser" && window.MediaRecorder) return recordVoice();
    const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!state.voiceEnabled || !Rec) return toast(Rec ? "Voice input is off in Preferences." : "Voice typing is not supported in this browser. Please type instead.", "error");
    const input = $("#chat-input"), btn = $("#voice-mic-btn"), before = input.value;
    const bar = document.createElement("div");
    bar.className = "voice-bar";
    bar.innerHTML = '<span class="voice-wave">' + "<i></i>".repeat(16) + '</span><time>0:00</time><select aria-label="Speech language"><option value="en-IN">English / Hinglish</option><option value="te-IN">తెలుగు</option><option value="hi-IN">हिन्दी</option></select><button type="button" data-v="stop">Done</button><button type="button" data-v="cancel">Cancel</button>';
    $("#chat-form").before(bar);
    const pick = bar.querySelector("select");
    pick.value = state.voiceLang || "en-IN";
    let done = "", part = "", live = true, rec, stream, audio, frame;
    const started = Date.now();
    const clock = setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000);
      bar.querySelector("time").textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
      if (s >= 120) end(true);
    }, 500);
    function end(keep) {
      if (!live) return;
      live = false;
      document.removeEventListener("visibilitychange", hidden);
      clearInterval(clock);
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((t) => t.stop());
      audio?.close();
      input.removeEventListener("input",keepTypedDraft);
      try { rec.abort(); } catch { /* already stopped */ }
      input.value = keep ? [before, done, part].join(" ").replace(/\s+/g, " ").trim().slice(0, 2000) : before;
      bar.remove();
      btn.classList.remove("recording");
      state.voice = null;
      input.focus();
    }
    function hidden() { if (document.hidden) end(true); }
    document.addEventListener("visibilitychange", hidden);
    function keepTypedDraft(){
      const typed=input.value;
      end(false);
      input.value=typed;
    }
    input.addEventListener("input",keepTypedDraft);
    function listen() {
      rec = new Rec();
      rec.lang = pick.value;
      rec.continuous = true;
      rec.interimResults = true;
      rec.onresult = (e) => {
        if(!live || rec!==source || e.target && e.target!==rec)return;
        let fin = "", mid = "";
        for (const r of e.results) r.isFinal ? (fin += r[0].transcript + " ") : (mid += r[0].transcript);
        rec.fin = fin;
        part = fin + mid;
        input.value = [before, done, part].join(" ").trim();
      };
      rec.onerror = (e) => {
        if(!live || rec!==source)return;
        if (e.error === "no-speech" || e.error === "aborted") return;
        toast(e.error === "not-allowed" ? "Microphone blocked. Allow it in your browser settings." : "Voice typing failed (" + e.error + "). Your text is kept.", "error");
        end(true);
      };
      // Browsers end sessions after pauses; restart until the person presses Done.
      const source=rec;
      rec.onend = () => {
        if(!live || source!==rec)return;
        source.onend=null;
        source.onresult=source.onerror=()=>{};
        done=[done,part].filter(Boolean).join(" ").trim();
        part="";
        setTimeout(()=>{if(live && source===rec)listen();},250);
      };
      try { rec.start(); } catch {
        toast("Dictation stopped. Your draft is saved. Tap the mic to retry.","error");
        end(true);
      }
    }
    bar.addEventListener("click", (e) => { const v = e.target.dataset.v; if (v) end(v === "stop"); });
    pick.addEventListener("change", () => rec.abort());
    window.speechSynthesis?.cancel();
    btn.classList.add("recording");
    state.voice = { end };
    listen();
    // Live level meter; skipped on phones, where a second mic stream can break recognition.
    if (!/Android|iPhone|iPad/i.test(navigator.userAgent)) navigator.mediaDevices?.getUserMedia({ audio: true }).then((m) => {
      if (!live) return m.getTracks().forEach((t) => t.stop());
      stream = m; audio = new AudioContext();
      const an = audio.createAnalyser(); an.fftSize = 64;
      audio.createMediaStreamSource(m).connect(an);
      const d = new Uint8Array(32), bars = bar.querySelectorAll("i");
      bar.classList.add("metered");
      (function draw() { an.getByteFrequencyData(d); bars.forEach((x, i) => (x.style.height = 4 + d[i] / 10 + "px")); frame = requestAnimationFrame(draw); })();
    }).catch(() => {});
  }

