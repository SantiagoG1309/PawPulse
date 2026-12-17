/* PawPulse frontend — Community challenges (verified actions, anti-bot) and FurKeep premium. */

const CH_ICON = { share: "↗", story: "✎", invite: "★" };

function savedActor() {
  try { return localStorage.getItem("pp_actor") || ""; } catch (e) { return ""; }
}

function renderChallenges(data) {
  const grid = $("#challenge-grid");
  const titles = {};
  (data.challenges || []).forEach((c) => { titles[c.id] = c.title; });
  grid.innerHTML = (data.challenges || []).map((c) => {
    const icon = CH_ICON[c.icon] || "★";
    const missionOpts = (c.available_missions || []).map((m) =>
      '<option value="' + esc(m.id) + '">' + esc(m.pet_name) + " · " + esc(m.state) + " · " + esc(SPECIES_NAME[Number(m.species)] || "Pet") + "</option>").join("");
    return (
      '<article class="card challenge-card">' +
        '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px"><span class="pts">+' + c.points + '</span><span class="chip chip-teal">' + icon + " verified action</span></div>" +
        "<h3>" + esc(c.title) + "</h3><p>" + esc(c.description) + "</p>" +
        '<div class="c-stats"><span>✓ ' + c.verified_actions + " verified</span><span>⛔ " + c.rejected_actions + " filtered</span></div>" +
        '<form class="challenge-form" data-challenge="' + esc(c.id) + '" data-minchars="' + (c.min_chars || 0) + '" novalidate>' +
          '<input name="actor_name" maxlength="30" placeholder="Your name (shown on leaderboard)" value="' + esc(savedActor()) + '" autocomplete="off" />' +
          (c.requires_ref ? '<select name="action_ref" aria-label="Choose mission">' + (missionOpts || '<option value="">No missions available</option>') + "</select>" : "") +
          (c.min_chars > 0 ? '<textarea name="content" maxlength="1200" placeholder="Write an original ' + c.min_chars + "+ character story for this pet (no links, phone numbers or copy-paste)…\"></textarea>" : "") +
          '<div class="hp-field" aria-hidden="true"><label>Website<input type="text" name="website" tabindex="-1" autocomplete="off" /></label></div>' +
          '<button type="submit" class="btn btn-small btn-primary">Submit for verification</button>' +
          '<span class="hint">' + esc(c.verification || "") + "</span>" +
        "</form>" +
      "</article>"
    );
  }).join("");

  const list = $("#anti-bot-list");
  if (list) list.innerHTML = (data.anti_bot_layers || []).map((x) => "<li>" + esc(x) + "</li>").join("");
  const st = data.stats || {};
  const statsEl = $("#community-stats");
  if (statsEl) {
    statsEl.innerHTML =
      '<div class="mini-stat"><strong>' + (st.verified_actions || 0) + "</strong><span>verified actions</span></div>" +
      '<div class="mini-stat"><strong>' + (st.rejected_actions || 0) + "</strong><span>rejected by bot filter</span></div>" +
      '<div class="mini-stat"><strong>' + (st.total_actions || 0) + "</strong><span>total attempts</span></div>";
  }
  const lb = $("#leaderboard");
  if (lb) {
    lb.innerHTML = (data.leaderboard || []).length
      ? data.leaderboard.map((x, i) =>
          '<li><span class="lb-rank">' + (i + 1) + '</span><span class="lb-name">' + esc(x.actor_name) +
          '<span class="lb-sub">' + x.verified_actions + ' verified action' + (x.verified_actions === 1 ? "" : "s") + '</span></span><span class="lb-points">' + x.points + " pts</span></li>"
        ).join("")
      : '<li class="hint">No verified actions yet — be the first.</li>';
  }
  const ra = $("#recent-actions");
  if (ra) {
    const recent = (data.recent_actions || []).slice().reverse();
    ra.innerHTML = recent.length
      ? recent.map((a) => {
          let flags = [];
          try { flags = typeof a.bot_flags === "string" ? JSON.parse(a.bot_flags) : (a.bot_flags || []); } catch (e) { flags = []; }
          return '<li><div class="ra-main"><strong>' + esc(a.actor_name) + "</strong><span>" + esc(titles[a.challenge_id] || a.challenge_id) + " · " + timeAgo(a.created_at) + "</span></div>" +
            (a.verified ? '<span class="chip chip-ok">+' + a.points_awarded + " pts</span>" : '<span class="chip chip-danger" title="' + esc(flags.join(", ")) + '">filtered</span>') + "</li>";
        }).join("")
      : '<li class="hint">No community actions yet.</li>';
  }
}

async function loadChallenges() {
  try {
    const data = await api("/api/challenges");
    state.challenges = data;
    renderChallenges(data);
  } catch (e) {
    toast("Could not load challenges: " + errText(e), "error");
  }
}

async function onChallengeSubmit(ev) {
  const form = ev.target.closest("form.challenge-form");
  if (!form) return;
  ev.preventDefault();
  const cid = form.dataset.challenge;
  const fd = new FormData(form);
  const actor = String(fd.get("actor_name") || "").trim();
  const minChars = Number(form.dataset.minchars || 0);
  const content = String(fd.get("content") || "").trim();
  const website = String(fd.get("website") || "");
  if (actor.length < 2) { toast("Enter your name (2–30 characters).", "error"); return; }
  if (minChars > 0 && content.length < minChars) { toast("Story must be at least " + minChars + " characters (currently " + content.length + ").", "error"); return; }
  const btn = form.querySelector("button[type=submit]");
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Verifying…";
  try {
    const body = { actor_name: actor, action_ref: fd.get("action_ref") || "", website };
    if (minChars > 0) body.content = content;
    const res = await securedPost("/api/challenges/" + encodeURIComponent(cid) + "/complete", "challenge", body);
    try { localStorage.setItem("pp_actor", actor); } catch (e) { /* ignore */ }
    if (res.verified) toast("Verified! +" + res.points_awarded + " points — " + res.actor_total_points + " total.");
    else toast("Bot filter rejected: " + ((res.flags || []).join(", ") || "unspecified"), "error");
    await loadChallenges();
  } catch (e) {
    toast(errText(e), "error");
    btn.disabled = false;
    btn.textContent = old;
  }
}

function initCommunity() {
  const grid = $("#challenge-grid");
  if (grid) grid.addEventListener("submit", onChallengeSubmit);
}

/* --------------------------------------------------------------- FurKeep */
function renderPremium(data) {
  const plan = data.plan || {}, stats = data.stats || {};
  const price = Number(plan.price_myr || 5);
  const rescue = Number(plan.rescue_share_myr || 3);
  const rescuePct = Math.max(1, Math.min(99, Math.round((rescue / price) * 100)));
  $("#premium-features").innerHTML = (plan.features || []).map((f) => "<li>" + esc(f) + "</li>").join("");
  const sv = $("#split-visual");
  if (sv) sv.innerHTML = '<div class="s-rescue" style="width:' + rescuePct + '%"></div><div class="s-platform" style="width:' + (100 - rescuePct) + '%"></div>';
  $("#premium-stats").innerHTML =
    '<div class="plan-stat"><strong>' + (stats.active_subscribers || 0) + "</strong><span>Active FurKeep members</span></div>" +
    '<div class="plan-stat"><strong>' + fmt(stats.rescue_pool_collected_myr) + "</strong><span>Rescue pool collected</span></div>" +
    '<div class="plan-stat"><strong>' + fmt(stats.rescue_pool_allocated_myr) + "</strong><span>Routed to missions</span></div>" +
    '<div class="plan-stat"><strong>' + (stats.grants || 0) + "</strong><span>Urgency-routed grants</span></div>";
  const mf = $("#money-flow");
  if (mf) {
    mf.innerHTML =
      '<div class="flow-node accent"><strong>Pet owner pays RM 5</strong><span>Monthly FurKeep care plan · simulated card / FPX · no real charge</span></div>' +
      '<span class="flow-arrow">→</span>' +
      '<div class="flow-node"><strong>RM ' + rescue.toFixed(0) + " rescue pool</strong><span>Routed by the urgency model to the most at-risk open mission</span></div>" +
      '<span class="flow-arrow">+</span>' +
      '<div class="flow-node"><strong>RM ' + (price - rescue).toFixed(0) + " platform share</strong><span>Covers hosting, inference and Trust &amp; Safety</span></div>" +
      '<span class="flow-arrow">→</span>' +
      '<div class="flow-node accent"><strong>Verified mission escrow</strong><span>All-or-nothing: released on goal · 5% success fee only on released funds</span></div>';
  }
  const rs = $("#recent-subs");
  if (rs) {
    const recent = data.recent_subscribers || [];
    rs.innerHTML = recent.length
      ? '<span class="hint" style="width:100%">Recent members</span>' + recent.map((s) => '<span class="sub-pill">' + esc(s.subscriber_name) + " &amp; " + esc(s.pet_name) + " · " + timeAgo(s.created_at) + "</span>").join("")
      : "";
  }
}

async function loadPremium() {
  try {
    const data = await api("/api/premium/plans");
    state.premium = data;
    renderPremium(data);
  } catch (e) {
    toast("Could not load FurKeep: " + errText(e), "error");
  }
}

async function onPremiumSubmit(ev) {
  ev.preventDefault();
  const msg = $("#premium-message");
  const name = ($("#fu-name").value || "").trim();
  const email = ($("#fu-email").value || "").trim();
  const pet = ($("#fu-pet").value || "").trim();
  const method = $("#fu-method").value;
  const website = $("#fu-website").value;
  if (name.length < 2 || name.length > 40) { setMsg(msg, "Please enter your name (2–40 characters).", "error"); return; }
  if (!/^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/.test(email)) { setMsg(msg, "Please enter a valid email.", "error"); return; }
  if (pet.length < 1 || pet.length > 30) { setMsg(msg, "Please enter your pet's name.", "error"); return; }
  const btn = $("#btn-subscribe");
  const old = btn.textContent;
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Activating FurKeep…';
  try {
    const res = await securedPost("/api/premium/subscribe", "premium", { subscriber_name: name, email, pet_name: pet, method, website });
    renderPremiumResult(res);
    setMsg(msg, res.message, "");
    $("#fu-name").value = "";
    $("#fu-email").value = "";
    $("#fu-pet").value = "";
    loadPremium();
    loadOverview();
  } catch (e) {
    setMsg(msg, errText(e), "error");
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}

function renderPremiumResult(res) {
  const s = res.subscription || {};
  const pay = res.payment || {};
  const alloc = res.allocation;
  const host = $("#premium-result");
  if (!host) return;
  host.innerHTML =
    '<div class="subscribe-result"><strong>Welcome to FurKeep, ' + esc(s.subscriber_name) + "!</strong>" +
    "<p>" + esc(res.message) + "</p>" +
    '<div class="receipt" style="margin:10px 0">' +
      '<div class="row"><span>Plan</span><span>FurKeep · ' + fmt(s.price_myr) + " / month</span></div>" +
      '<div class="row"><span>Rescue pool share</span><span>' + fmt(s.rescue_share_myr) + "</span></div>" +
      '<div class="row"><span>Platform share</span><span>' + fmt(s.platform_share_myr) + "</span></div>" +
      '<div class="row"><span>Payment</span><span>' + esc(pay.brand || "Simulated payment") + "</span></div>" +
      '<div class="row"><span>Reference</span><span>' + esc(pay.reference || s.ref) + "</span></div>" +
    "</div>" +
    (alloc
      ? '<div style="background:#fff;border-radius:12px;padding:10px 12px;margin-bottom:10px"><strong>RM ' + Number(alloc.grant_myr).toFixed(2) + " routed to " + esc(alloc.mission.pet_name) + " (" + esc(alloc.mission.id) + ")</strong>" +
        '<div class="hint" style="margin:2px 0 8px">' + esc(alloc.reason) + " · mission now at " + alloc.mission.progress_pct + "% of its goal" + (alloc.funded ? " — fully funded! 🎉" : "") + "</div>" +
        '<button class="btn btn-small btn-ghost" data-fu-view="' + esc(alloc.mission.id) + '">View ' + esc(alloc.mission.pet_name) + "'s mission</button></div>"
      : '<p class="hint">No open missions to route this grant to right now; the share stays in the rescue pool.</p>') +
    '<p class="hint">' + esc(pay.disclaimer || "SIMULATED PAYMENT HOOK — no real money moves.") + "</p></div>";
}

function initPremium() {
  const form = $("#premium-form");
  if (form) form.addEventListener("submit", onPremiumSubmit);
  const host = $("#premium-result");
  if (host) host.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-fu-view]");
    if (b) openMissionModal(b.dataset.fuView);
  });
}
