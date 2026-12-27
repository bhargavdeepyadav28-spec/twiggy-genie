// Twiggy Genie: groups. Shares global scope; load order is set in index.html.
  // --- Bonus: Group Ordering ---

  async function startGroupOrderFromMenu(event) {
    if (!requireAuth("Sign in to create a group order.")) return;
    const trigger=event?.currentTarget;
    const restaurant=trigger?.id==="friends-start"?state.cart?.restaurant_id:state.currentMenuRest;
    if (!restaurant) {
      $("#cart-drawer-backdrop").classList.add("hidden");
      resetFilterState();
      $("#explore-query").value="";
      setExploreMode("restaurants");
      switchView("explore");
      return;
    }
    if(trigger)trigger.disabled=true;
    try {
      const g = await api("/api/groups", {
        method: "POST",
        body: JSON.stringify({
          restaurant_id: restaurant,
          title: `${state.user.name.split(" ")[0]}'s Group Order`,
        }),
      });
      openGroupOrder(g.code);
    } catch (err) {
      if (err.name === "AbortError") return;
      toast(err.message, "error");
    } finally { if(trigger)trigger.disabled=false; }
  }

  function backFromGroup(){
    const panel=$("#group-modal-backdrop");
    panel.classList.add("hidden");
    const parent=panel.dataset.parent;
    delete panel.dataset.parent;
    if(parent==="cart" && state.user) openCartDrawer();
    if(parent==="menu") $("#menu-modal-backdrop").classList.remove("hidden");
  }

  async function openGroupOrder(code) {
    const panel=$("#group-modal-backdrop");
    if(panel.classList.contains("hidden")){
      const visible=id=>!$(id).classList.contains("hidden");
      panel.dataset.parent=visible("#cart-drawer-backdrop")?"cart":visible("#menu-modal-backdrop")?"menu":"";
      $("#menu-modal-backdrop").classList.add("hidden");
    }
    $("#cart-drawer-backdrop").classList.add("hidden");
    const requestedCode=code.trim().toUpperCase();
    $("#group-modal-backdrop").classList.remove("hidden");
    const body = $("#group-modal-body");
    body.innerHTML = `<p class="muted-sm">Loading group order…</p>`;
    try {
      const g = await api(`/api/groups/${encodeURIComponent(requestedCode)}`);
      if(g.invitation){
        $("#group-modal-title").textContent="Group invitation";
        $("#group-modal-sub").textContent=g.restaurant_name;
        body.innerHTML='<p>Join to see participants and their picks.</p><button class="btn btn-primary" type="button">Join group</button>';
        const join=body.querySelector("button");
        join.onclick=async()=>{
          if(!requireAuth("Sign in to join the group."))return;
          join.disabled=true;
          try{await api("/api/groups/"+encodeURIComponent(g.code)+"/join",{method:"POST"});await openGroupOrder(g.code);}
          catch(err){join.disabled=false;toast(err.message,"error");}
        };
        return;
      }
      const menu = await api(`/api/restaurants/${encodeURIComponent(g.restaurant_id)}/menu`);
      state.activeGroupCode=g.code;
      let shareUrl = g.code;
      $("#group-modal-title").textContent = g.title;
      $("#group-modal-sub").textContent = `${g.restaurant_name} · Code ${g.code} · Status: ${g.status}`;
      const isHost = state.user && state.user.id === g.host_user_id;

      body.innerHTML = `
        <div class="mcp-snippet" style="margin-bottom:14px">
          <code>${esc(shareUrl)}</code>
          <button class="btn btn-outline btn-sm" id="copy-group-link-btn" type="button">Copy code</button>
        </div>
        <div class="form-row-2" style="margin-bottom:14px">
          <input type="text" id="group-participant-name" placeholder="Your name" value="${esc(state.user ? state.user.name.split(" ")[0] : "")}" />

        </div>
        <img class="group-cover" alt="" src="${esc(cuisineImage(menu.restaurant?.cuisine || menu.dishes[0]?.restaurant_cuisine))}">
        <input type="search" id="group-search" placeholder="Search this menu" aria-label="Search this menu">
        <div class="group-grid">${menu.dishes.map((d, i) => `<div class="group-card" data-name="${esc(d.name.toLowerCase())}"><img loading="lazy" alt="" data-view-dish="${esc(d.id)}" src="${esc(dishImage(d.name, d.restaurant_cuisine, d.category))}"><button type="button" class="dish-link" data-view-dish="${esc(d.id)}">${esc(d.name)}</button><span>${formatINR(d.price)}</span><button type="button" class="btn btn-primary btn-sm" data-group-add="${esc(d.id)}" ${i === 0 ? 'id="group-add-item-btn"' : ""} ${g.status !== "OPEN" ? "disabled" : ""}>Add</button></div>`).join("")}</div>
        <div id="group-split"></div>
        ${
          isHost && g.status!=="LOCKED"
            ? `<button class="btn btn-primary" id="group-import-btn" type="button">Add group items to my cart</button>`
            : ""
        }
      `;
      menu.dishes.forEach((d) => dishCache.set(String(d.id), d));
      $("#group-search").addEventListener("input", (e) => body.querySelectorAll(".group-card").forEach((c) => (c.hidden = !c.dataset.name.includes(e.target.value.toLowerCase()))));
      const split = $("#group-split");
      const showSplit = (x) => {
        if(x.invitation){body.replaceChildren();openGroupOrder(g.code);return;}
        body.querySelectorAll("[data-group-add]").forEach(b=>b.disabled=x.status!=="OPEN");
        const locked=x.status==="LOCKED";
        for(const field of body.querySelectorAll(".group-grid,#group-search,.group-cover,.form-row-2"))field.hidden=locked;
        if(locked) $("#group-modal-sub").textContent=x.restaurant_name+" · Group checkout";
        const track=document.createElement("section");
        if(x.tracking){
          const t=x.tracking;
          track.className="shared-status";
          track.setAttribute("role","status");
          track.textContent="Group order "+t.id+" · "+t.status.replaceAll("_"," ")+(t.minutes?" · About "+t.minutes+" min left":"");
        }
        const me = state.user?.id, hosting = me === x.host_user_id;
        const act = (a, label, id = "") => `<button type="button" class="btn btn-outline btn-sm" data-act="${a}" data-id="${esc(id)}">${label}</button>`;
        const joined = x.members.some((m) => m.user_id === me);
        const people = `<p>${x.members.length} participant(s) · ${esc(x.status.toLowerCase())}</p>` + x.members.map((m) => `<div class="preview-line"><span><b class="avatar">${esc(m.name[0])}</b> ${esc(m.name)}${m.user_id === x.host_user_id ? " (host)" : ""}</span><span>${x.status !== "LOCKED" && m.user_id !== x.host_user_id && (hosting || m.user_id === me) ? act("remove", m.user_id === me ? "Leave group" : "Remove", m.user_id) : ""}</span></div>`).join("") + (me && !joined && x.status === "OPEN" ? act("join", "Join group") : "") + (hosting && x.status !== "LOCKED" ? act("status", x.status === "OPEN" ? "Close group" : "Reopen group", x.status === "OPEN" ? "false" : "true") : "");
        const mine = (i) => x.status === "OPEN" && state.user && [i.user_id, x.host_user_id].includes(state.user.id);
        const rows = x.items.map((i) => `<div class="preview-line"><span><b class="avatar">${esc(i.participant_name.slice(0, 1).toUpperCase())}</b> ${esc(i.participant_name)}: ${i.quantity}× ${esc(i.dish_name)}</span><span>${mine(i) ? [[i.quantity - 1, "−"], [i.quantity + 1, "+"], [0, "Remove"]].map(([q, label]) => `<button type="button" class="btn btn-outline btn-sm" data-item="${i.item_id}" data-qty="${q}">${label}</button>`).join(" ") : ""} ${formatINR(i.line_total)}</span></div>`).join("");
        const by = Object.create(null);
        x.items.forEach(i=>{const k=i.user_id||i.participant_name;by[k]=(by[k]||0)+i.line_total;});
        const n = Object.keys(by).length;
        split.innerHTML = people + (x.items.length ? "" : "<p>No food added yet.</p>") + rows + `<p>Subtotal ${formatINR(x.subtotal)} · Delivery ${formatINR(x.delivery_fee)} · GST ${formatINR(x.tax)} · Total ${formatINR(x.total_amount)}</p>` + Object.entries(by).map(([k, v]) => `<div class="preview-line"><span>${esc(x.items.find(i=>(i.user_id||i.participant_name)===k)?.participant_name || "Member")}: items</span><span>${formatINR(v)}</span></div>`).join("") + (n ? `<p>${n} participant(s). Equal split with fees: ${formatINR(x.total_amount / n)} each.</p>` : "");
        if(x.tracking){
          const stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"];
          const step=stages.indexOf(x.tracking.status);
          if(step>=0){
            const progress=document.createElement("progress");
            progress.setAttribute("aria-label","Group delivery progress");
            progress.max=stages.length;
            progress.value=step+1;
            track.append(progress);
          }
          split.prepend(track);
        }else if(locked){
          track.className="shared-status";
          track.textContent="Picks sent to the host’s cart. Waiting for a matching order.";
          split.prepend(track);
        }
        const summary=body.querySelector("#group-import-btn");
        if(summary){
          summary.hidden=x.status==="LOCKED" || !x.items.length;
          summary.textContent="Add group to cart · "+formatINR(x.total_amount);
        }
      };
      showSplit(g);
      split.addEventListener("click", async (e) => {
        const a = e.target.closest("[data-act]");
        if (a) {
          if (a.dataset.act !== "join" && !confirm(a.textContent + "?")) return;
          const base = `/api/groups/${encodeURIComponent(g.code)}`;
          const [path, method] = { join: ["/join", "POST"], remove: ["/members/" + encodeURIComponent(a.dataset.id), "DELETE"], status: ["/status?open=" + a.dataset.id, "POST"] }[a.dataset.act];
          try { showSplit(await api(base + path, { method })); toast("Group updated.", "success"); }
          catch (err) { toast(err.message, "error"); }
          return;
        }
        const b = e.target.closest("[data-item]");
        if (!b) return;
        try { showSplit(await api(`/api/groups/${encodeURIComponent(g.code)}/items/${b.dataset.item}?quantity=${b.dataset.qty}`, { method: "PUT" })); }
        catch (err) { toast(err.message, "error"); }
      });
      const timer = setInterval(async () => {
        if (!split.isConnected || !split.offsetParent) return clearInterval(timer);
        try { showSplit(await api(`/api/groups/${encodeURIComponent(g.code)}`)); } catch { clearInterval(timer); }
      }, 4000);
      api("/api/share-base").then((r) => {
        const code = body.querySelector(".mcp-snippet code");
        if (r.url) shareUrl = `${r.url}/?group=${encodeURIComponent(g.code)}`;
        code.textContent = r.url ? shareUrl : `Group code ${g.code} (no public link: set APP_BASE_URL)`;
        if(r.url)body.querySelector("#copy-group-link-btn").textContent="Copy link";
        else code.textContent="Group code "+g.code+" · Join on the same server";
      }).catch(() => {});
      $("#copy-group-link-btn").addEventListener("click", () => {
        copyText(shareUrl, shareUrl===g.code?"Group code copied!":"Group link copied!");
      });
      body.querySelectorAll("[data-group-add]").forEach((btn) => btn.addEventListener("click", async () => {
        const name = $("#group-participant-name").value.trim() || "Guest";
        const dishId = btn.dataset.groupAdd;
        try {
          await api(`/api/groups/${encodeURIComponent(g.code)}/items`, {
            method: "POST",
            body: JSON.stringify({ participant_name: name, dish_id: dishId, quantity: 1 }),
          });
          toast("Added to group order!", "success");
          openGroupOrder(g.code);
        } catch (err) {
      if (err.name === "AbortError") return;
          toast(err.message, "error");
        }
      }));
      $("#group-import-btn")?.addEventListener("click", async () => {
        try {
          state.cart = await api(`/api/groups/${encodeURIComponent(g.code)}/import`, {
            method: "POST",
          });
          $("#cart-badge").textContent = String(state.cart.item_count);
          $("#group-modal-backdrop").classList.add("hidden");
          openCartDrawer();
          state.activeGroupCode=g.code;
          $("#friends-resume").hidden=false;
          $("#friends").open=false;
          toast("Group items imported to your cart!", "success");
        } catch (err) {
      if (err.name === "AbortError") return;
          toast(err.message, "error");
        }
      });
    } catch (err) {
      if (err.name === "AbortError") return;
      body.innerHTML = `<p class="muted-sm">${esc(err.message)}</p>`;
    }
  }

