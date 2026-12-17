/* PawPulse frontend — Rescuer Studio: AI goal optimizer, counterfactual tips, Fraud Shield pre-check, publish. */

const STUDIO_PRESETS = {
  legit: {
    "st-pet-name": "Mochi", "st-species": "2", "st-breed": "Domestic Short Hair", "st-age": "14", "st-gender": "2", "st-state": "Selangor", "st-health": "1", "st-fee": "0",
    "st-vaccinated": "1", "st-dewormed": "1", "st-sterilized": "1", "st-photo": "6", "st-video": "0",
    "st-description": "Meet Mochi, a sweet tabby rescued near Shah Alam. She is vaccinated, dewormed and litter trained, loves cuddles and gets along with children. DM us to arrange a meet-and-greet in Selangor.",
    "st-goal": "450", "st-duration": "30", "st-sponsor": "1",
    "st-applicant": "Nurul Huda", "st-org": "individual", "st-email": "nurul@example.my", "st-phone": "+60123456789", "st-verified": true,
    "st-account-age": "420", "st-campaigns": "1", "st-bank-days": "999", "st-photo-reuse": "0.05", "st-velocity": "2", "st-ip-ratio": "0.92", "st-mismatch": "0.05", "st-prior-flags": "0", "st-phone-verified": true, "st-id-verified": true,
  },
  newbie: {
    "st-pet-name": "Biscuit", "st-species": "1", "st-breed": "Mixed Breed", "st-age": "8", "st-gender": "1", "st-state": "Johor", "st-health": "2", "st-fee": "0",
    "st-vaccinated": "2", "st-dewormed": "2", "st-sterilized": "2", "st-photo": "4", "st-video": "0",
    "st-description": "Biscuit was found wandering near a construction site in Johor Bahru. He is friendly with people and other dogs, and we are raising funds for his vaccination and food while he waits for a foster family. We are a new small rescue group and this is our first listing.",
    "st-goal": "900", "st-duration": "30", "st-sponsor": "0",
    "st-applicant": "Farhana Yusof", "st-org": "individual", "st-email": "farhana@example.my", "st-phone": "+60135550123", "st-verified": false,
    "st-account-age": "25", "st-campaigns": "1", "st-bank-days": "999", "st-photo-reuse": "0.1", "st-velocity": "1", "st-ip-ratio": "0.8", "st-mismatch": "0.12", "st-prior-flags": "0", "st-phone-verified": false, "st-id-verified": false,
  },
  redflag: {
    "st-pet-name": "URGENT", "st-species": "2", "st-breed": "Mixed Breed", "st-age": "8", "st-gender": "2", "st-state": "Selangor", "st-health": "2", "st-fee": "0",
    "st-vaccinated": "3", "st-dewormed": "3", "st-sterilized": "3", "st-photo": "0", "st-video": "0",
    "st-description": "URGENT URGENT help my cat surgery NOW!!! send money fast!!!",
    "st-goal": "4800", "st-duration": "14", "st-sponsor": "0",
    "st-applicant": "Quick Fund", "st-org": "individual", "st-email": "quick@example.my", "st-phone": "+60123456789", "st-verified": false,
    "st-account-age": "1", "st-campaigns": "6", "st-bank-days": "2", "st-photo-reuse": "0.9", "st-velocity": "40", "st-ip-ratio": "0.12", "st-mismatch": "0.85", "st-prior-flags": "2", "st-phone-verified": false, "st-id-verified": false,
  },
};

function updateDescCount() {
  const d = $("#st-description");
  const c = $("#st-desc-count");
  if (d && c) c.textContent = d.value.length + " / 2000 characters";
}

function applyPreset(name) {
  const p = STUDIO_PRESETS[name];
  if (!p) return;
  Object.keys(p).forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (el.type === "checkbox") el.checked = !!p[id];
    else el.value = String(p[id]);
  });
  updateDescCount();
  setMsg($("#studio-message"), "Scenario loaded — press “Analyze with AI”.", "");
  const form = $("#studio-form");
  if (form) form.scrollIntoView({ behavior: "smooth", block: "start" });
}

function collectStudioPayload() {
  const v = (id) => { const el = document.getElementById(id); return el ? el.value : ""; };
  const c = (id) => { const el = document.getElementById(id); return !!(el && el.checked); };
  const n = (id, d = 0) => { const x = Number(v(id)); return Number.isFinite(x) ? x : d; };
  return {
    species: Number(v("st-species")), pet_name: v("st-pet-name").trim(), breed: v("st-breed").trim() || "Mixed Breed",
    age_months: n("st-age", 12), gender: Number(v("st-gender")), state: v("st-state"), health: Number(v("st-health")), fee: n("st-fee", 0),
    vaccinated: Number(v("st-vaccinated")), dewormed: Number(v("st-dewormed")), sterilized: Number(v("st-sterilized")),
    photo_amt: n("st-photo", 0), video_amt: n("st-video", 0), description: v("st-description").trim(),
    requested_goal: n("st-goal", 0), duration_days: n("st-duration", 30), sponsor_match: n("st-sponsor", 0),
    applicant_name: v("st-applicant").trim(), org_type: v("st-org"), contact_email: v("st-email").trim(), contact_phone: v("st-phone").trim(),
    rescuer_verified: c("st-verified"),
    account_age_days: n("st-account-age", 0), campaigns_last_30d: n("st-campaigns", 0), bank_change_days: n("st-bank-days", 999),
    photo_reuse_sim: n("st-photo-reuse", 0.05), donor_velocity_1h: n("st-velocity", 0), unique_ip_ratio: n("st-ip-ratio", 0.9),
    identity_mismatch: n("st-mismatch", 0), prior_flags: n("st-prior-flags", 0),
    phone_verified: c("st-phone-verified"), id_verified: c("st-id-verified"), website: v("st-website"),
  };
}

function validateStudio(p) {
  if (!p.pet_name || p.pet_name.length < 2 || p.pet_name.length > 32) return "Pet name must be 2–32 characters.";
  if (!p.description || p.description.length < 20) return "Please write a description of at least 20 characters so donors know the story.";
  if (!(p.requested_goal >= 100 && p.requested_goal <= 10000)) return "Requested goal must be between RM 100 and RM 10,000.";
  if (!(p.duration_days >= 7 && p.duration_days <= 90)) return "Funding window must be between 7 and 90 days.";
  if (!p.applicant_name || p.applicant_name.length < 2) return "Please enter the rescuer or applicant name.";
  if (!/^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/.test(p.contact_email)) return "Please enter a valid contact email.";
  if (p.contact_phone && !/^\+?[0-9\s\-]{8,16}$/.test(p.contact_phone)) return "Contact phone must be 8–16 digits, e.g. +60123456789.";
  return null;
}

function ringSvg(p, color) {
  const val = Math.max(0, Math.min(1, Number(p) || 0));
  const c = 2 * Math.PI * 34;
  const off = c * (1 - val);
  return (
    '<svg class="ring" viewBox="0 0 92 92" role="img" aria-label="' + Math.round(100 * val) + '% funded probability">' +
    '<circle cx="46" cy="46" r="34" fill="none" stroke="#e4ede8" stroke-width="9"/>' +
    '<circle cx="46" cy="46" r="34" fill="none" stroke="' + color + '" stroke-width="9" stroke-linecap="round" stroke-dasharray="' + c.toFixed(1) + '" stroke-dashoffset="' + off.toFixed(1) + '" transform="rotate(-90 46 46)"/>' +
    '<text x="46" y="49" text-anchor="middle" font-size="17" font-weight="800" fill="#1e2a26">' + Math.round(100 * val) + "%</text>" +
    '<text x="46" y="62" text-anchor="middle" font-size="7" font-weight="700" fill="#8a958f" letter-spacing=".6">FUNDED</text></svg>'
  );
}

function renderSummary(ai) {
  const req = ai.requested || {};
  const delta = Number(ai.expected_released_myr || 0) - Number(req.expected_released_myr || 0);
  const ringColor = req.p_full >= 0.55 ? "#14786c" : "#e2603f";
  $("#studio-summary").innerHTML =
    '<div class="ai-top">' + ringSvg(req.p_full, ringColor) +
      '<div><span class="eyebrow" style="margin-bottom:4px">Funding forecast at your requested goal</span>' +
      "<h3>AI plan: " + fmt0(ai.suggested_goal_myr) + " over " + ai.suggested_duration_days + " days</h3>" +
      '<p class="hint" style="font-size:.84rem;margin-top:5px">Requested ' + fmt0(req.goal_myr) + " · " + pct(req.p_full, 1) + " chance · " + fmt(req.expected_released_myr) + " expected released<br>" +
      "At the AI goal: <strong>" + pct(ai.suggested_p_full, 1) + "</strong> chance · <strong>" + fmt(ai.expected_released_myr) + "</strong> expected released" +
      (delta !== 0 ? " (" + (delta > 0 ? "+" : "−") + fmt(Math.abs(delta)).replace("RM ", "RM ") + ")" : "") + " · ~" + ai.expected_days_to_goal + " days to goal</p></div></div>" +
    '<div class="ai-kpis">' +
      '<div class="ai-kpi good"><strong>' + fmt0(ai.suggested_goal_myr) + "</strong><span>AI-suggested goal</span></div>" +
      '<div class="ai-kpi good"><strong>' + pct(ai.suggested_p_full, 0) + "</strong><span>P(funded) at AI goal</span></div>" +
      '<div class="ai-kpi"><strong>' + fmt0(ai.expected_released_myr) + "</strong><span>Expected released</span></div>" +
      '<div class="ai-kpi"><strong>' + Number(ai.urgency_score).toFixed(0) + "/100</strong><span>Urgency score</span></div>" +
      '<div class="ai-kpi"><strong>' + pct(ai.p_stall, 1) + "</strong><span>Stall risk</span></div>" +
      '<div class="ai-kpi"><strong>' + Number(ai.description_quality).toFixed(0) + "/100</strong><span>Description score</span></div>" +
    "</div>" +
    (ai.priority_reasons && ai.priority_reasons.length
      ? '<p class="hint" style="margin-top:10px">Priority signals: ' + ai.priority_reasons.map(esc).join(" · ") + "</p>" : "");
}

function renderCurve(ai, reqGoal) {
  const curve = ai.curve || {};
  const sugGoal = Number(ai.suggested_goal_myr);
  let goals = curve.goal || [];
  let ps = curve.p_full || [];
  let ex = curve.expected_released || [];
  if (!goals.length) { $("#studio-curve").innerHTML = '<p class="hint">Curve unavailable.</p>'; return; }
  // Zoom the x-axis to the region around the requested / AI-suggested goal so the
  // probability drop-off and the expected-payout hump stay easy to read.
  const xcap = Math.min(goals[goals.length - 1], Math.max(1500, Math.ceil((Math.max(reqGoal, sugGoal) + 300) / 100) * 100));
  const keep = goals.map((g) => g <= xcap);
  goals = goals.filter((_, i) => keep[i]);
  ps = ps.filter((_, i) => keep[i]);
  ex = ex.filter((_, i) => keep[i]);
  const gmin = goals[0], gmax = goals[goals.length - 1];
  const W = 560, H = 250, pl = 46, pr = 36, pt = 22, pb = 36;
  const x = (g) => pl + ((g - gmin) / (gmax - gmin)) * (W - pl - pr);
  const y = (v) => pt + (1 - Math.max(0, Math.min(1, v))) * (H - pt - pb);
  let s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Funding probability and expected released funds by goal">';
  [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
    const yy = y(v);
    s += '<line x1="' + pl + '" y1="' + yy + '" x2="' + (W - pr) + '" y2="' + yy + '" stroke="#e9e1d4" stroke-width="1"' + (v > 0 ? ' stroke-dasharray="3 4"' : "") + "/>";
    s += '<text x="' + (pl - 8) + '" y="' + (yy + 3.5) + '" text-anchor="end" font-size="10.5" fill="#8a958f">' + Math.round(v * 100) + "%</text>";
  });
  const rawTicks = [gmin, 250, 500, 750, 1000, 1500, 2000, 2500, 3000, 4000, 5000, gmax].filter((t) => t >= gmin && t <= gmax);
  const minGap = (gmax - gmin) / 6;
  const ticks = rawTicks.sort((a, b) => a - b).filter((t, i, arr) => i === 0 || i === arr.length - 1 || arr.filter((u) => Math.abs(u - t) < minGap * 0.6).length <= 2);
  Array.from(new Set(ticks)).forEach((t) => {
    s += '<text x="' + x(t).toFixed(1) + '" y="' + (H - 14) + '" text-anchor="middle" font-size="10.5" fill="#8a958f">RM ' + t + "</text>";
  });
  let area = "M " + x(goals[0]).toFixed(1) + " " + y(0).toFixed(1) + " ";
  goals.forEach((g, i) => { area += "L " + x(g).toFixed(1) + " " + y(Math.max(0, ps[i])).toFixed(1) + " "; });
  area += "L " + x(goals[goals.length - 1]).toFixed(1) + " " + y(0).toFixed(1) + " Z";
  s += '<path d="' + area + '" fill="rgba(20,120,108,.11)"/>';
  const line = goals.map((g, i) => (i ? "L " : "M ") + x(g).toFixed(1) + " " + y(ps[i]).toFixed(1)).join(" ");
  s += '<path d="' + line + '" fill="none" stroke="#14786c" stroke-width="2.6" stroke-linejoin="round"/>';
  const emax = Math.max.apply(null, ex.concat([1]));
  const expLine = goals.map((g, i) => (i ? "L " : "M ") + x(g).toFixed(1) + " " + y(ex[i] / emax).toFixed(1)).join(" ");
  s += '<path d="' + expLine + '" fill="none" stroke="#c94a2b" stroke-width="1.8" stroke-dasharray="5 4" opacity=".85"/>';
  const near = (g) => { let bi = 0, bd = Infinity; goals.forEach((gg, i) => { const dd = Math.abs(gg - g); if (dd < bd) { bd = dd; bi = i; } }); return bi; };
  const mark = (g, color, label, row) => {
    if (g < gmin || g > gmax) return "";
    const xx = x(g), i = near(g), yy = y(ps[i]);
    const rightSide = xx > W * 0.68;
    const tx = xx + (rightSide ? -7 : 7), anchor = rightSide ? "end" : "start";
    const ly = pt + (row === 0 ? 0 : 14);
    return '<line x1="' + xx.toFixed(1) + '" y1="' + pt + '" x2="' + xx.toFixed(1) + '" y2="' + (H - pb) + '" stroke="' + color + '" stroke-width="1.4" stroke-dasharray="4 3"/>' +
      '<circle cx="' + xx.toFixed(1) + '" cy="' + yy.toFixed(1) + '" r="5" fill="#fff" stroke="' + color + '" stroke-width="2.6"/>' +
      '<text x="' + tx.toFixed(1) + '" y="' + ly + '" text-anchor="' + anchor + '" font-size="11.5" font-weight="700" fill="' + color + '">' + label + "</text>";
  };
  const close = Math.abs(x(reqGoal) - x(sugGoal)) < 120;
  s += mark(reqGoal, "#e2603f", "Requested RM " + Math.round(reqGoal), 0);
  s += mark(sugGoal, "#a1700a", "AI goal RM " + Math.round(sugGoal), close ? 1 : 0);
  s += "</svg>";
  $("#studio-curve").innerHTML = s;
}

function renderSuggestions(ai) {
  const el = $("#studio-suggestions");
  const list = ai.suggestions || [];
  let html = '<div class="card-head"><div><h3>Counterfactual boosters</h3><p class="hint">What happens to P(fully funded) if you improve one thing at your requested goal</p></div></div>';
  if (!list.length) {
    html += '<p class="hint">Your listing already scores well on every lever we test. Publish with the AI goal to maximise expected released funds.</p>';
  } else {
    html += list.map((x, i) =>
      '<div class="suggestion"><span class="icon">' + (i + 1) + "</span><div><strong>" + esc(x.label) + "</strong>" +
      '<div class="hint" style="font-size:.82rem">' + esc(x.detail) + "</div>" +
      '<div style="margin-top:4px;display:flex;gap:6px;flex-wrap:wrap"><span class="chip chip-teal">' + (x.p_full_delta_pp >= 0 ? "+" : "−") + Math.abs(Number(x.p_full_delta_pp)).toFixed(1) + " pp → " + pct(x.new_p_full, 0) + " funded</span>" +
      (Math.abs(Number(x.expected_released_delta_myr)) >= 1
        ? '<span class="chip chip-gold">' + (x.expected_released_delta_myr >= 0 ? "+" : "−") + fmt0(Math.abs(x.expected_released_delta_myr)) + " expected released</span>"
        : "") + "</div></div></div>"
    ).join("");
  }
  el.innerHTML = html;
}

function renderFraud(f) {
  const el = $("#studio-fraud");
  const tier = f.tier || "allow";
  const cls = tier === "block" ? "block" : tier === "review" ? "review" : "allow";
  const label = tier === "block" ? "BLOCK & ESCALATE" : tier === "review" ? "MANUAL REVIEW" : "ALLOW";
  const chipCls = tier === "block" ? "chip-danger" : tier === "review" ? "chip-gold" : "chip-ok";
  const thr = f.thresholds || {};
  const hasThr = thr.review != null && thr.block != null;
  const rules = f.rule_pass || {};
  const hits = f.rule_hits || [];
  const score = Math.min(100, Math.max(0, Number(f.risk_score) || 0));
  el.className = "card fraud-card " + cls;
  el.innerHTML =
    '<div class="fraud-head"><div><span class="eyebrow" style="margin-bottom:2px">Fraud Shield pre-check</span><h3>Hybrid supervised + anomaly model</h3></div>' +
      '<span class="chip ' + chipCls + '">' + label + "</span></div>" +
    '<div style="display:flex;align-items:baseline;gap:10px"><span class="fraud-score ' + cls + '">' + Number(f.risk_score).toFixed(1) + '</span><span class="hint">/ 100 hybrid risk score' + (f.supervised_probability != null ? " · supervised " + pct(f.supervised_probability, 1) : "") + (f.anomaly_percentile != null ? " · anomaly p" + Math.round(100 * f.anomaly_percentile) : "") + "</span></div>" +
    '<div class="fraud-meter"><div class="needle" style="left:' + score + '%"></div></div>' +
    '<div class="fraud-scale"><span>Allow' + (hasThr ? " &lt; " + pct(thr.review, 1) : "") + "</span><span>Review" + (hasThr ? " ≥ " + pct(thr.block, 1) + " → block" : "") + "</span></div>" +
    '<h4>Why</h4><ul class="reasons-list">' + (f.reasons || []).map((r) => "<li>" + esc(r) + "</li>").join("") + "</ul>" +
    (Object.keys(rules).length
      ? '<h4>Rule checks (' + hits.length + " triggered)</h4><ul class=\"rule-list\">" + Object.keys(rules).map((k) => '<li class="' + (rules[k] ? "" : "hit") + '">' + esc(k) + "</li>").join("") + "</ul>"
      : "") +
    '<p class="hint" style="margin-top:12px">Allow → live in feed instantly · Review → held for Trust &amp; Safety queue · Block → never reaches donors. All decisions are logged in Ops.</p>';
}

function renderStudio() {
  const st = state.studio;
  if (!st.result) return;
  $("#studio-empty").hidden = true;
  const panel = $("#studio-panel");
  panel.hidden = false;
  const old = $("#studio-publish-result");
  if (old) old.remove();
  if (st.published) {
    const p = st.published;
    const titles = { live: "Mission published — live in the donor feed", pending_review: "Application received — queued for Trust & Safety review", blocked: "Application blocked by the Fraud Shield" };
    const icons = { live: "✓", pending_review: "⏳", blocked: "⛔" };
    const m = p.mission || {};
    const extra = p.stage === "live"
      ? '<button class="btn btn-small btn-primary" data-open-mission="' + esc(m.id) + '">Open mission ' + esc(m.id) + "</button>"
      : '<button class="btn btn-small btn-ghost" data-go-ops="1">Open Ops queue →</button>';
    panel.insertAdjacentHTML("afterbegin",
      '<div id="studio-publish-result" class="result-banner ' + esc(p.stage) + '"><div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">' +
      "<div><h3>" + icons[p.stage] + " " + titles[p.stage] + "</h3><p>" + esc(p.message) + "</p>" +
      (p.app ? '<p class="hint" style="margin-top:4px">Fraud Shield: ' + esc(p.app.decision || p.app.tier) + " · risk score " + Number(p.app.risk_score).toFixed(1) + "/100</p>" : "") +
      "</div>" + extra + "</div></div>");
  }
  renderSummary(st.result.ai);
  renderCurve(st.result.ai, Number(st.payload.requested_goal));
  renderSuggestions(st.result.ai);
  renderFraud(st.result.fraud);
}

async function runStudioAnalyze() {
  const payload = collectStudioPayload();
  const err = validateStudio(payload);
  const msg = $("#studio-message");
  if (err) { setMsg(msg, err, "error"); return; }
  setMsg(msg, "Scoring funding curve and screening with Fraud Shield…", "");
  const btn = $("#btn-analyze");
  btn.disabled = true;
  const old = btn.textContent;
  btn.innerHTML = '<span class="spinner"></span> Analyzing…';
  try {
    const res = await postJSON("/api/studio/analyze", Object.assign({ client_id: CLIENT_ID }, payload));
    state.studio = { payload, result: res, published: null };
    renderStudio();
    setMsg(msg, "Analysis ready below — " + (res.fraud.tier === "allow" ? "Fraud Shield: allow (ready to publish)." : "Fraud Shield: " + res.fraud.decision + "."), res.fraud.tier === "allow" ? "" : "warn");
    if (window.innerWidth < 900) { const panel = $("#studio-results"); if (panel) panel.scrollIntoView({ behavior: "smooth", block: "start" }); }
  } catch (e) {
    setMsg(msg, errText(e), "error");
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}

async function publishStudio() {
  const payload = collectStudioPayload();
  const err = validateStudio(payload);
  const msg = $("#studio-message");
  if (err) { setMsg(msg, err, "error"); return; }
  const btn = $("#btn-publish");
  btn.disabled = true;
  const old = btn.textContent;
  btn.innerHTML = '<span class="spinner"></span> Screening &amp; publishing…';
  try {
    const res = await securedPost("/api/missions", "studio", payload);
    cacheMissions([res.mission]);
    const prev = state.studio.result;
    const fraud = prev && prev.payload && JSON.stringify(prev.payload) === JSON.stringify(payload)
      ? prev.fraud
      : { risk_score: res.application.risk_score, risk_probability: res.application.risk_score / 100, anomaly_percentile: null, tier: res.application.tier, decision: res.application.decision, reasons: res.application.reasons, rule_hits: res.application.rule_hits, thresholds: {}, rule_pass: null };
    state.studio = { payload, result: { ai: res.ai, fraud }, published: { stage: res.stage, message: res.message, mission: res.mission, app: res.application } };
    renderStudio();
    setMsg(msg, res.message, res.stage === "live" ? "" : "warn");
    const panel = $("#studio-results");
    if (panel) panel.scrollIntoView({ behavior: "smooth", block: "start" });
    loadOverview();
    loadFeed(true);
    loadDigest();
  } catch (e) {
    setMsg(msg, errText(e), "error");
  } finally {
    btn.disabled = false;
    btn.textContent = old;
  }
}

function initStudio() {
  const form = $("#studio-form");
  if (!form) return;
  form.addEventListener("submit", (ev) => { ev.preventDefault(); runStudioAnalyze(); });
  $$(".preset-btn").forEach((b) => b.addEventListener("click", () => applyPreset(b.dataset.preset)));
  const desc = $("#st-description");
  if (desc) desc.addEventListener("input", updateDescCount);
  const an = $("#btn-analyze");
  if (an) an.addEventListener("click", runStudioAnalyze);
  const pub = $("#btn-publish");
  if (pub) pub.addEventListener("click", publishStudio);
  const panel = $("#studio-results");
  if (panel) panel.addEventListener("click", (ev) => {
    const om = ev.target.closest("[data-open-mission]");
    if (om) { openMissionModal(om.dataset.openMission); return; }
    const go = ev.target.closest("[data-go-ops]");
    if (go) switchTab("ops");
  });
  updateDescCount();
}
