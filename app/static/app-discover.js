/* PawPulse frontend — Discover tab: AI-ranked feed, hero card, mission detail, donor digest, donate modal. */

const SPECIES_NAME = { 1: "Dog", 2: "Cat" };
const SORT_LABELS = { urgency: "most urgent first", ending: "ending soonest", progress: "closest to goal", newest: "newest first", goal: "smallest goal" };

function initials(str) {
  return String(str || "?").split(/\s+/).slice(0, 2).map((w) => w[0] || "").join("").toUpperCase();
}
function speciesName(s) { return SPECIES_NAME[Number(s)] || "Pet"; }

function renderHero(m) {
  state.heroId = m.id;
  const av = $("#hero-feature-avatar");
  const hue = m.art ? m.art.hue : 160;
  if (av) {
    av.style.background = "linear-gradient(140deg, hsl(" + hue + ", 60%, 93%), hsl(" + ((hue + 28) % 360) + ", 60%, 82%))";
    av.innerHTML = petSvg(m);
  }
  const set = (sel, v) => { const el = $(sel); if (el) el.textContent = v; };
  set("#hero-feature-score", "Urgency " + Number(m.urgency_score || 0).toFixed(0) + "/100");
  set("#hero-feature-name", m.pet_name);
  set("#hero-feature-meta", m.species_name + " · " + m.breed + " · " + m.state + " · " + ageLabel(m.age_months));
  set("#hero-feature-raised", fmt(m.raised_myr) + " of " + fmt0(m.goal_myr) + " (" + m.progress_pct + "%)");
  set("#hero-float-goal", fmt0(m.suggested_goal_myr || m.goal_myr));
  const pf = $("#hero-feature-progress");
  if (pf) pf.style.width = Math.max(3, Math.min(100, Number(m.progress_pct || 0))) + "%";
}

/* -------------------------------------------------------------------- feed */
async function loadFeed(reset) {
  const f = state.feed;
  if (reset) { f.offset = 0; f.items = []; }
  const seq = ++f.seq;
  const params = new URLSearchParams({ status: f.status, sort: f.sort, limit: String(f.limit), offset: String(f.offset) });
  if (f.species) params.set("species", f.species);
  if (f.state) params.set("state", f.state);
  if (f.q) params.set("q", f.q);
  const grid = $("#mission-grid");
  if (reset) grid.innerHTML = '<div class="empty-list">Loading missions…</div>';
  try {
    const data = await api("/api/feed?" + params.toString());
    if (seq !== f.seq) return;
    f.total = data.total;
    f.counts = data.counts;
    f.items = reset ? data.items : f.items.concat(data.items);
    state.loaded.feed = true;
    cacheMissions(data.items);
    renderFeed();
    if (reset && f.status === "open" && !f.species && !f.state && !f.q && data.items.length) renderHero(data.items[0]);
  } catch (e) {
    if (seq !== f.seq) return;
    grid.innerHTML = '<div class="empty-list">Could not load missions: ' + esc(errText(e)) + "</div>";
  }
}

function missionCardHtml(m) {
  const hue = m.art ? m.art.hue : 160;
  const bg = "linear-gradient(150deg, hsl(" + hue + ", 62%, 94%), hsl(" + ((hue + 26) % 360) + ", 58%, 84%))";
  const badges = [];
  if (m.urgency_score >= 55) badges.push('<span class="chip chip-urgent">AI priority ' + Number(m.urgency_score).toFixed(0) + "</span>");
  else if (m.urgency_score >= 35) badges.push('<span class="chip chip-gold">Watch ' + Number(m.urgency_score).toFixed(0) + "</span>");
  badges.push('<span class="chip chip-soft">' + esc(m.species_name) + "</span>");
  const statusBadge =
    m.status === "funded" ? '<span class="chip chip-ok mission-status-badge">Funded ✓</span>' :
    m.status === "expired" ? '<span class="chip chip-danger mission-status-badge">Expired</span>' : "";
  const aiRow = [];
  if (m.p_full_at_goal != null && m.status === "open") aiRow.push('<span class="chip chip-teal">P(funded) ' + pct(m.p_full_at_goal, 0) + "</span>");
  if (m.sponsor_match > 0) aiRow.push('<span class="chip chip-gold">' + (m.sponsor_match >= 1 ? "1:1" : "1:0.5") + " sponsor match</span>");
  if (m.status === "open" && m.days_left <= 7) aiRow.push('<span class="chip chip-urgent">' + m.days_left + "d left</span>");
  const timeText = m.status === "open" ? m.days_left + " days left" : (m.status === "funded" ? "Funded " + timeAgo(m.funded_at) : m.status);
  return (
    '<article class="card mission-card">' +
      '<div class="mission-media" style="background:' + bg + '">' +
        '<div class="mission-badges">' + badges.join("") + "</div>" + statusBadge + petSvg(m) +
      "</div>" +
      '<div class="mission-body">' +
        '<div class="mission-title-row"><h3>' + esc(m.pet_name) + '</h3><span class="mission-meta">' + esc(m.breed) + "</span></div>" +
        '<div class="mission-meta">' + esc(m.species_name) + " · " + ageLabel(m.age_months) + " · " + esc(m.state) + " · " + esc(timeText) + "</div>" +
        '<p class="mission-desc">' + esc(m.description) + "</p>" +
        '<div><div class="progress"><div class="progress-fill" style="width:' + Math.max(2, Math.min(100, m.progress_pct)) + '%"></div></div>' +
        '<div class="mission-progress-row"><span>' + fmt(m.raised_myr) + " raised</span><span>" + m.progress_pct + "% of " + fmt0(m.goal_myr) + "</span></div></div>" +
        (aiRow.length ? '<div class="mission-ai-row">' + aiRow.join("") + "</div>" : "") +
        '<div class="mission-foot"><span class="rescuer">by ' + esc(m.rescuer_name || "Rescuer") + (m.rescuer_verified ? " ✓" : "") + "</span>" +
          '<div class="mission-actions">' +
            '<button class="btn btn-small btn-ghost" data-action="detail" data-id="' + esc(m.id) + '">Details</button>' +
            (m.status === "open" ? '<button class="btn btn-small btn-primary" data-action="donate" data-id="' + esc(m.id) + '">Donate</button>' : "") +
          "</div></div>" +
      "</div>" +
    "</article>"
  );
}

function renderFeed() {
  const f = state.feed;
  const grid = $("#mission-grid");
  grid.innerHTML = f.items.length
    ? f.items.map(missionCardHtml).join("")
    : '<div class="empty-list">No missions match these filters yet. Try “All pets” or clear the search.</div>';
  const fc = $("#feed-count");
  if (fc) {
    const st = f.status === "open" ? "open" : (f.status === "funded" ? "funded" : "open + funded");
    fc.textContent = "Showing " + f.items.length + " of " + f.total + " " + st + " missions · sorted by " + (SORT_LABELS[f.sort] || f.sort);
  }
  const lm = $("#load-more");
  if (lm) lm.hidden = f.items.length >= f.total;
}

/* --------------------------------------------------------------- digest */
function renderDigest(dig) {
  const d = dig.donor;
  const profile = $("#digest-profile");
  if (profile) {
    profile.innerHTML =
      "<div><strong>" + esc(d.donor_name) + '</strong> <span class="hint">· ' + esc(d.segment) + " segment · avg gift " + fmt(d.avg_gift_myr) + "</span></div>" +
      '<div class="tags"><span class="chip chip-teal">Prefers ' + esc(speciesName(d.pref_species)) + 's</span>' +
      '<span class="chip chip-soft">' + esc(d.pref_state) + '</span><span class="chip chip-gold">AI top ' + dig.digest.length + " of open missions</span></div>";
  }
  const grid = $("#digest-grid");
  if (!dig.digest.length) { grid.innerHTML = '<div class="empty-list">' + esc(dig.note || "No open missions available right now.") + "</div>"; return; }
  grid.innerHTML = dig.digest.map((x) => {
    const m = x.mission;
    const hue = m.art ? m.art.hue : 160;
    const bg = "linear-gradient(150deg, hsl(" + hue + ", 62%, 94%), hsl(" + ((hue + 26) % 360) + ", 58%, 84%))";
    return (
      '<article class="card digest-card">' +
        '<span class="digest-rank" title="AI rank">#' + x.rank + "</span>" +
        '<div class="digest-top"><div class="digest-avatar" style="background:' + bg + '">' + petSvg(m) + "</div>" +
          '<div class="digest-title"><strong>' + esc(m.pet_name) + "</strong><span>" + esc(m.species_name) + " · " + esc(m.breed) + " · " + esc(m.state) + " · " + ageLabel(m.age_months) + "</span></div></div>" +
        '<div class="digest-metrics">' +
          '<div class="digest-metric"><strong>' + pct(x.p_donate, 0) + "</strong><span>P(donate)</span></div>" +
          '<div class="digest-metric"><strong>' + fmt0(x.recommended_ask_myr) + "</strong><span>AI ask</span></div>" +
          '<div class="digest-metric"><strong>' + fmt0(x.expected_gift_myr) + "</strong><span>Expected gift</span></div>" +
        "</div>" +
        '<ul class="digest-reasons">' + (x.reasons || []).map((r) => "<li>" + esc(r) + "</li>").join("") + "</ul>" +
        '<div class="mission-progress-row"><span>' + fmt0(m.raised_myr) + " of " + fmt0(m.goal_myr) + " raised</span><span>" + m.days_left + "d left</span></div>" +
        '<div class="progress"><div class="progress-fill" style="width:' + Math.max(2, Math.min(100, m.progress_pct)) + '%"></div></div>' +
        '<div style="display:flex;gap:8px"><button class="btn btn-small btn-primary" style="flex:1" data-digest-donate="' + esc(m.id) + '" data-amount="' + Number(x.recommended_ask_myr).toFixed(0) + '">Donate ' + fmt0(x.recommended_ask_myr) + '</button>' +
        '<button class="btn btn-small btn-ghost" data-digest-detail="' + esc(m.id) + '">Details</button></div>' +
      "</article>"
    );
  }).join("");
}

async function loadDigest() {
  try {
    if (!state.donors) {
      const data = await api("/api/donors");
      state.donors = data.donors || [];
      const sel = $("#donor-persona-select");
      sel.innerHTML = state.donors.map((x) => '<option value="' + esc(x.donor_id) + '">' + esc(x.donor_name) + " · " + esc(x.segment) + "</option>").join("");
      if (!state.donorId && state.donors.length) state.donorId = state.donors[0].donor_id;
      sel.value = state.donorId || "";
    }
    if (!state.donorId) return;
    const dig = await api("/api/donors/" + encodeURIComponent(state.donorId) + "/digest");
    state.digest = dig;
    cacheMissions((dig.digest || []).map((x) => x.mission));
    renderDigest(dig);
  } catch (e) {
    const grid = $("#digest-grid");
    if (grid) grid.innerHTML = '<div class="empty-list">Digest unavailable: ' + esc(errText(e)) + "</div>";
  }
}

/* ------------------------------------------------------- mission detail modal */
function openModalEl(el) { el.hidden = false; document.body.style.overflow = "hidden"; }
function closeModalEl(el) { el.hidden = true; if ($("#donate-modal").hidden && $("#mission-modal").hidden) document.body.style.overflow = ""; }

async function openMissionModal(id) {
  const modal = $("#mission-modal");
  const content = $("#mission-modal-content");
  openModalEl(modal);
  content.innerHTML = '<div class="loading-line">Scoring mission with the live funding model…</div>';
  try {
    const m = await api("/api/missions/" + encodeURIComponent(id));
    cacheMissions([m]);
    renderMissionModal(m);
  } catch (e) {
    content.innerHTML = '<p style="padding:20px">Could not load mission: ' + esc(errText(e)) + "</p>";
  }
}
function closeMissionModal() { const el = $("#mission-modal"); if (el) closeModalEl(el); }

function renderMissionModal(m) {
  const content = $("#mission-modal-content");
  const hue = m.art ? m.art.hue : 160;
  const bg = "linear-gradient(135deg, hsl(" + hue + ", 64%, 93%), hsl(" + ((hue + 28) % 360) + ", 58%, 83%))";
  const rel = m.release;
  const ai = m.ai;
  const statusChip = m.status === "open" ? '<span class="chip chip-teal">Open · ' + m.days_left + " days left</span>" :
    m.status === "funded" ? '<span class="chip chip-ok">Funded ✓</span>' :
    m.status === "expired" ? '<span class="chip chip-danger">Expired — refunded</span>' :
    '<span class="chip chip-danger">' + esc(m.status) + "</span>";
  const detail = { Dog: "Dog", Cat: "Cat" }[m.species_name] || "Pet";
  const kv = [
    ["Species / breed", detail + " · " + m.breed],
    ["Age / gender", ageLabel(m.age_months) + " · " + (m.gender === 1 ? "Male" : m.gender === 2 ? "Female" : "Mixed group")],
    ["Health", ["", "Healthy", "Minor injury / illness", "Severe injury / illness", "Not sure"][m.health] || "—"],
    ["Vaccinated / dewormed / sterilised", [m.vaccinated === 1 ? "Yes" : "No", m.dewormed === 1 ? "Yes" : "No", m.sterilized === 1 ? "Yes" : "No"].join(" / ")],
    ["Location", m.state],
    ["Rescuer", (m.rescuer_name || "Rescuer") + (m.rescuer_verified ? " ✓ verified" : " · unverified") + " (" + m.org_type + ")"],
    ["Listing", m.photo_amt + " photos · " + m.video_amt + " videos · fee " + fmt0(m.fee)],
    ["Deadline", shortTime(m.deadline_at)],
  ];
  let aiBox = "";
  if (ai && !ai.error) {
    const better = ai.suggested_goal_myr !== m.goal_myr;
    aiBox =
      '<div class="md-box" style="background:var(--teal-soft)"><h4>Live AI forecast</h4>' +
      '<div class="metric-line"><span>P(fully funded) at current goal</span><strong>' + pct(ai.p_full_now, 1) + "</strong></div>" +
      '<div class="metric-line"><span>Expected released funds</span><strong>' + fmt(ai.expected_released_now_myr) + "</strong></div>" +
      '<div class="metric-line"><span>AI-suggested goal</span><strong>' + fmt0(ai.suggested_goal_myr) + " (" + pct(ai.suggested_p_full, 0) + ")</strong></div>" +
      '<div class="metric-line"><span>Expected released at AI goal</span><strong>' + fmt(ai.suggested_expected_released_myr) + "</strong></div>" +
      '<p class="metric-note">' + esc(ai.note || "") + "</p></div>";
  } else if (ai && ai.error) {
    aiBox = '<div class="md-box"><h4>Live AI forecast</h4><p class="hint">' + esc(ai.error) + "</p></div>";
  }
  let releaseBox = "";
  if (m.status === "funded" && rel) {
    releaseBox =
      '<div class="md-box" style="background:var(--ok-soft);margin-top:12px"><h4>Escrow release</h4>' +
      '<div class="metric-line"><span>Released to rescuer</span><strong>' + fmt(rel.released_myr) + "</strong></div>" +
      '<div class="metric-line"><span>Platform success fee (5%)</span><strong>' + fmt(rel.success_fee_myr) + "</strong></div>" +
      '<div class="metric-line"><span>Simulated payout to rescuer</span><strong>' + fmt(rel.rescuer_payout_myr) + "</strong></div>" +
      '<p class="metric-note">Funded ' + timeAgo(rel.funded_at) + " · Stripe Connect test mode</p></div>";
  }
  const donations = (m.recent_donations || []).length
    ? '<ul class="md-donations">' + m.recent_donations.map((d) =>
        "<li><span>" + esc(d.donor_name) + (d.channel === "furkeep_pool" ? ' <span class="chip chip-teal">FurKeep</span>' : "") + "</span><strong>" + fmt(d.amount_myr) + "</strong></li>").join("") + "</ul>"
    : '<p class="hint">No cleared donations yet. Be the first to back this rescue.</p>';
  content.innerHTML =
    '<div class="md-hero" style="background:' + bg + '"><div class="md-avatar">' + petSvg(m) + "</div>" +
      '<div><h2 id="mission-modal-title">' + esc(m.pet_name) + "</h2>" +
      '<div class="meta">' + esc(m.species_name) + " · " + esc(m.breed) + " · " + ageLabel(m.age_months) + " · " + esc(m.state) + "</div>" +
      '<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap">' + statusChip +
      (m.urgency_score >= 45 ? '<span class="chip chip-urgent">AI urgency ' + Number(m.urgency_score).toFixed(0) + "/100</span>" : "") +
      (m.sponsor_match > 0 ? '<span class="chip chip-gold">Sponsor match active</span>' : "") + "</div></div></div>" +
    '<div class="progress"><div class="progress-fill" style="width:' + Math.max(2, Math.min(100, m.progress_pct)) + '%"></div></div>' +
    '<div class="mission-progress-row" style="margin-bottom:14px"><span>' + fmt(m.raised_myr) + " raised of " + fmt0(m.goal_myr) + " goal (" + m.progress_pct + "%)</span>" +
      "<span>" + (m.status === "open" ? fmt0(m.goal_gap_myr) + " to go" : (m.status === "funded" ? fmt0(m.released_myr) + " released" : "")) + "</span></div>" +
    '<p class="md-desc">' + esc(m.description) + "</p>" +
    '<div class="md-grid"><div><div class="md-box"><h4>Pet &amp; rescuer details</h4><dl class="md-kv">' +
      kv.map((r) => "<dt>" + esc(r[0]) + "</dt><dd>" + esc(r[1]) + "</dd>").join("") + "</dl></div>" +
      '<div class="md-box" style="margin-top:12px"><h4>Why PawPulse flagged this pet (urgency ' + Number(m.urgency_score || 0).toFixed(0) + "/100)</h4>" +
      '<ul class="urgency-reasons">' + (m.urgency_reasons || []).map((r) => "<li>" + esc(r) + "</li>").join("") + "</ul></div></div>" +
      "<div>" + aiBox + releaseBox +
      '<div class="md-box" style="margin-top:12px"><h4>Recent cleared donations</h4>' + donations + "</div></div></div>" +
    '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:18px;align-items:center">' +
      (m.status === "open" ? '<button class="btn btn-primary" data-md-donate="' + esc(m.id) + '">Donate to ' + esc(m.pet_name) + " (simulated)</button>" : "") +
      '<button class="btn btn-ghost" data-md-close>Close</button>' +
      '<span class="hint">All-or-nothing: funds release only if the goal is reached by the deadline.</span></div>';
}

/* ------------------------------------------------------------- donate modal */
function closeDonateModal() { const el = $("#donate-modal"); if (el) { closeModalEl(el); state.donate = null; } }

async function openDonate(missionId, presetAmount) {
  let m = findMission(missionId);
  if (!m) {
    try { m = await api("/api/missions/" + encodeURIComponent(missionId)); cacheMissions([m]); }
    catch (e) { toast(errText(e), "error"); return; }
  }
  if (m.status !== "open") { toast("This mission is " + m.status + " and cannot accept donations.", "error"); return; }
  let amount = Number(presetAmount) || 50;
  amount = Math.max(5, Math.min(2000, Math.round(amount)));
  state.donate = {
    mission: m, amount, tip: true, method: "fpx", donorId: "",
    idem: "dn-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 8),
  };
  openModalEl($("#donate-modal"));
  renderDonateForm();
  ensureNonce("donate").catch(() => {});
}

function renderDonateForm() {
  const d = state.donate;
  if (!d) return;
  const m = d.mission;
  const amts = [10, 25, 50, 100];
  const donors = state.donors || [];
  const donorOpts = '<option value="">Guest donor (not linked to a persona)</option>' +
    donors.map((x) => '<option value="' + esc(x.donor_id) + '">' + esc(x.donor_name) + " · " + esc(x.segment) + " · avg " + fmt0(x.avg_gift_myr) + "</option>").join("");
  $("#donate-content").innerHTML =
    '<div class="sim-badge">SIMULATED PAYMENT · TEST MODE · NO REAL MONEY MOVES</div>' +
    '<h2 id="donate-title">Back ' + esc(m.pet_name) + "</h2>" +
    '<p class="sub">' + esc(m.species_name) + " · " + esc(m.breed) + " · " + esc(m.state) + " — " + fmt(m.raised_myr) + " raised of " + fmt0(m.goal_myr) + " (" + m.progress_pct + "%)</p>" +
    '<div class="progress" style="margin-bottom:16px"><div class="progress-fill" style="width:' + Math.max(2, Math.min(100, m.progress_pct)) + '%"></div></div>' +
    '<form class="donate-form" id="donate-form" novalidate>' +
      '<div class="donate-amounts" id="dn-amounts">' + amts.map((a) => '<button type="button" class="amt-btn' + (a === d.amount ? " active" : "") + '" data-amt="' + a + '">RM ' + a + "</button>").join("") + "</div>" +
      '<label>Or enter an amount (RM 5 – RM 2,000)<input id="dn-amount" type="number" min="5" max="2000" step="1" value="' + d.amount + '" /></label>' +
      '<label>Your name<input id="dn-name" maxlength="40" placeholder="e.g. Aisyah Rahman" autocomplete="name" /></label>' +
      '<label>Donating as (optional persona)<select id="dn-donor">' + donorOpts + "</select></label>" +
      '<label>Payment method (simulated)<select id="dn-method">' +
        '<option value="fpx">FPX Online Banking (test mode)</option>' +
        '<option value="card">Visa •••• 4242 (test mode)</option>' +
        '<option value="ewallet">Touch \'n Go eWallet (test mode)</option></select></label>' +
      '<label class="checkbox-row"><input type="checkbox" id="dn-tip" checked /> <span>Add a 2% optional top-up to keep PawPulse running</span></label>' +
      '<div class="hp-field" aria-hidden="true"><label>Website<input type="text" id="dn-website" tabindex="-1" autocomplete="off" /></label></div>' +
      '<div class="donate-breakdown" id="dn-breakdown"></div>' +
      '<div class="donate-note">All-or-nothing escrow: your payment is authorised now (simulated) and released to the rescuer only when the mission hits its goal. If the deadline passes, the donation is refunded.</div>' +
      '<div class="form-message error" id="dn-error" style="display:none"></div>' +
      '<button type="submit" class="btn btn-primary btn-block" id="dn-submit">Donate (simulated)</button>' +
    "</form>";
  updateDonateBreakdown();
}

function updateDonateBreakdown() {
  const d = state.donate;
  if (!d) return;
  const amtEl = $("#dn-amount"), tipEl = $("#dn-tip"), bd = $("#dn-breakdown"), btn = $("#dn-submit");
  if (!amtEl || !tipEl || !bd) return;
  const amount = Math.max(0, Number(amtEl.value) || 0);
  const tip = tipEl.checked ? Math.round(amount * 0.02 * 100) / 100 : 0;
  const total = amount + tip;
  bd.innerHTML =
    '<div class="row"><span>Gift to ' + esc(d.mission.pet_name) + " (escrow)</span><span>" + fmt(amount) + "</span></div>" +
    '<div class="row"><span>Optional 2% top-up for PawPulse</span><span>' + fmt(tip) + "</span></div>" +
    '<div class="row total"><span>Total charged (simulated)</span><span>' + fmt(total) + "</span></div>";
  if (btn) { btn.disabled = false; btn.textContent = "Donate " + fmt(total) + " (simulated)"; }
  $$("#dn-amounts .amt-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.amt) === amount));
}

async function submitDonation(ev) {
  ev.preventDefault();
  const d = state.donate;
  if (!d) return;
  const errEl = $("#dn-error");
  const fail = (msg) => { errEl.textContent = msg; errEl.style.display = "block"; };
  const amount = Number($("#dn-amount").value);
  const name = ($("#dn-name").value || "").trim();
  const donorId = $("#dn-donor").value || null;
  const method = $("#dn-method").value;
  const tip = $("#dn-tip").checked;
  const website = $("#dn-website").value;
  if (!Number.isFinite(amount) || amount < 5 || amount > 2000) return fail("Enter a donation amount between RM 5 and RM 2,000.");
  if (name.length < 2 || name.length > 40) return fail("Please enter your name (2–40 characters).");
  errEl.style.display = "none";
  const btn = $("#dn-submit");
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Processing test payment…';
  try {
    const res = await securedPost("/api/donations", "donate", {
      mission_id: d.mission.id, amount_myr: amount, method, donor_name: name, donor_id: donorId, tip, website, idempotency_key: d.idem,
    });
    renderDonateSuccess(res);
    loadOverview();
    loadFeed(true);
    loadDigest();
  } catch (e) {
    btn.disabled = false;
    updateDonateBreakdown();
    fail(errText(e));
  }
}

const METHOD_LABEL = { fpx: "FPX Online Banking (test)", card: "Visa •••• 4242 (test)", ewallet: "Touch 'n Go eWallet (test)" };
function renderDonateSuccess(res) {
  const dn = res.mission || {};
  const d = res.donation;
  const held = res.held_for_review;
  const funded = res.funded;
  const total = Number(d.amount_myr) + Number(d.tip_myr || 0);
  const brand = (res.payment && res.payment.brand) || METHOD_LABEL[d.method] || d.method;
  let extra = "";
  if (funded && res.mission) {
    const released = Number(res.mission.released_myr || 0);
    const fee = Math.round(released * 0.05 * 100) / 100;
    extra =
      '<div class="receipt" style="background:var(--ok-soft)">' +
      '<div style="font-weight:800;margin-bottom:4px">Mission fully funded — escrow released</div>' +
      '<div class="row"><span>Released to rescuer</span><span>' + fmt(released) + "</span></div>" +
      '<div class="row"><span>Platform success fee (5%)</span><span>' + fmt(fee) + "</span></div>" +
      '<div class="row"><span>Simulated rescuer payout</span><span>' + fmt(released - fee) + "</span></div></div>";
  }
  $("#donate-content").innerHTML =
    '<div class="donate-success">' +
      '<div class="big">' + (held ? "⏳" : funded ? "🎉" : "❤️") + "</div>" +
      "<h2>" + (held ? "Held for Trust & Safety review" : funded ? "Mission fully funded!" : "Thank you, " + esc(d.donor_name) + "!") + "</h2>" +
      "<p>" + esc(res.message) + "</p>" +
      '<div class="receipt">' +
        '<div class="row"><span>Donation to ' + esc(dn.pet_name || "") + "</span><span>" + fmt(d.amount_myr) + "</span></div>" +
        '<div class="row"><span>Optional top-up (2%)</span><span>' + fmt(d.tip_myr || 0) + "</span></div>" +
        '<div class="row"><span>Total charged (test mode)</span><span>' + fmt(total) + "</span></div>" +
        '<div class="row"><span>Payment method</span><span>' + esc(brand) + "</span></div>" +
        '<div class="row"><span>Payment reference</span><span>' + esc((res.payment && res.payment.reference) || d.ref) + "</span></div>" +
        '<div class="row"><span>Donation status</span><span>' + esc(d.status) + (res.idempotent_replay ? " (idempotent replay)" : "") + "</span></div>" +
        (res.mission ? '<div class="row"><span>Mission progress</span><span>' + fmt(res.mission.raised_myr) + " of " + fmt0(res.mission.goal_myr) + " (" + res.mission.progress_pct + "%)</span></div>" : "") +
      "</div>" + extra +
      '<p class="donate-note" style="margin:10px 0 16px">' + esc((res.payment && res.payment.disclaimer) || "SIMULATED PAYMENT HOOK — no real money moves.") + "</p>" +
      '<div style="display:flex;gap:8px;justify-content:center;flex-wrap:wrap">' +
        '<button class="btn btn-primary" data-dn-close>Back to missions</button>' +
        (res.mission ? '<button class="btn btn-ghost" data-dn-view="' + esc(res.mission.id) + '">View mission</button>' : "") +
      "</div></div>";
}

/* ------------------------------------------------------------------- wiring */
function initDiscover() {
  $$("#status-segmented .seg").forEach((b) => b.addEventListener("click", () => {
    $$("#status-segmented .seg").forEach((x) => x.classList.toggle("active", x === b));
    state.feed.status = b.dataset.status;
    loadFeed(true);
  }));
  $$("#species-chips .chip-filter").forEach((b) => b.addEventListener("click", () => {
    $$("#species-chips .chip-filter").forEach((x) => x.classList.toggle("active", x === b));
    state.feed.species = b.dataset.species;
    loadFeed(true);
  }));
  const st = $("#state-select");
  if (st) st.addEventListener("change", () => { state.feed.state = st.value; loadFeed(true); });
  const so = $("#sort-select");
  if (so) so.addEventListener("change", () => { state.feed.sort = so.value; loadFeed(true); });
  const search = $("#feed-search");
  let tmr = null;
  if (search) search.addEventListener("input", () => {
    clearTimeout(tmr);
    tmr = setTimeout(() => { state.feed.q = search.value.trim(); loadFeed(true); }, 260);
  });
  const lm = $("#load-more");
  if (lm) lm.addEventListener("click", () => {
    state.feed.offset += state.feed.limit;
    lm.disabled = true;
    loadFeed(false).finally(() => { lm.disabled = false; });
  });
  const grid = $("#mission-grid");
  if (grid) grid.addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-action]");
    if (!btn) return;
    if (btn.dataset.action === "detail") openMissionModal(btn.dataset.id);
    if (btn.dataset.action === "donate") openDonate(btn.dataset.id, 50);
  });
  const hb = $("#hero-browse");
  if (hb) hb.addEventListener("click", () => { const el = $(".feed-section"); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" }); });
  const hf = $("#hero-feature-open");
  if (hf) hf.addEventListener("click", () => { if (state.heroId) openMissionModal(state.heroId); });

  const dsel = $("#donor-persona-select");
  if (dsel) dsel.addEventListener("change", () => { state.donorId = dsel.value; loadDigest(); });
  const dgrid = $("#digest-grid");
  if (dgrid) dgrid.addEventListener("click", (ev) => {
    const don = ev.target.closest("[data-digest-donate]");
    if (don) { openDonate(don.dataset.digestDonate, Number(don.dataset.amount) || 50); return; }
    const det = ev.target.closest("[data-digest-detail]");
    if (det) openMissionModal(det.dataset.digestDetail);
  });

  const mmc = $("#mission-modal-content");
  if (mmc) mmc.addEventListener("click", (ev) => {
    const don = ev.target.closest("[data-md-donate]");
    if (don) { const id = don.dataset.mdDonate; closeMissionModal(); openDonate(id, 50); return; }
    if (ev.target.closest("[data-md-close]")) closeMissionModal();
  });
  const mclose = $("#mission-modal-close");
  if (mclose) mclose.addEventListener("click", closeMissionModal);
  const mback = $("#mission-modal");
  if (mback) mback.addEventListener("click", (ev) => { if (ev.target === mback) closeMissionModal(); });

  const dc = $("#donate-content");
  if (dc) {
    dc.addEventListener("click", (ev) => {
      const amtBtn = ev.target.closest(".amt-btn");
      if (amtBtn) {
        const inp = $("#dn-amount");
        if (inp) { inp.value = amtBtn.dataset.amt; updateDonateBreakdown(); }
        return;
      }
      if (ev.target.closest("[data-dn-close]")) { closeDonateModal(); return; }
      const view = ev.target.closest("[data-dn-view]");
      if (view) { const id = view.dataset.dnView; closeDonateModal(); openMissionModal(id); }
    });
    dc.addEventListener("input", (ev) => {
      if (ev.target && (ev.target.id === "dn-amount" || ev.target.id === "dn-name")) updateDonateBreakdown();
    });
    dc.addEventListener("change", (ev) => {
      if (ev.target && (ev.target.id === "dn-tip" || ev.target.id === "dn-method" || ev.target.id === "dn-donor")) updateDonateBreakdown();
    });
    dc.addEventListener("submit", (ev) => {
      if (ev.target && ev.target.id === "donate-form") submitDonation(ev);
    });
  }
  const dclose = $("#donate-close");
  if (dclose) dclose.addEventListener("click", closeDonateModal);
  const dback = $("#donate-modal");
  if (dback) dback.addEventListener("click", (ev) => { if (ev.target === dback) closeDonateModal(); });
}
