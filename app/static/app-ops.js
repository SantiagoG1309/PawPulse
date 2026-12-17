/* PawPulse frontend — Ops & Impact: queues, ledger, payouts, model metrics, live unit economics. */

const BUCKET_LABELS = { escrow: "Escrow (open missions)", platform: "Platform revenue", rescue_pool: "FurKeep rescue pool", sponsor_pool: "Sponsor pool", rescuer_payouts: "Rescuer payouts", refunds: "Simulated refunds" };
const FLAG_LABELS = { donation_velocity: "Donation velocity", high_amount: "High amount (≥ RM 1,000)", amount_vs_profile: "Amount vs donor profile (> 6× avg)", mission_burst: "Mission burst (≥ 20 in 10 min)" };
const TIER_CHIP = { block: "chip-danger", review: "chip-gold", allow: "chip-ok" };

async function loadOps() {
  try {
    const [ov, apps, flagged, ledger, payouts] = await Promise.all([
      api("/api/admin/overview"),
      api("/api/admin/applications?status=" + encodeURIComponent(state.appsStatus)),
      api("/api/admin/donations?status=pending_review"),
      api("/api/admin/ledger?limit=40"),
      api("/api/admin/payouts"),
    ]);
    state.ops = { ov, apps, flagged, ledger, payouts };
    renderOpsStats(ov);
    renderBuckets(ledger.totals);
    renderLedger(ledger.entries);
    renderPayouts(payouts);
    renderApplications(apps);
    renderFlaggedDonations(flagged);
  } catch (e) {
    toast("Could not load Ops data: " + errText(e), "error");
  }
  loadMetrics();
  loadEconomics();
}

function renderOpsStats(ov) {
  const im = ov.impact, q = ov.queues;
  const tile = (val, label, alert) => '<div class="ops-stat' + (alert ? " alert" : "") + '"><strong>' + val + "</strong><span>" + label + "</span></div>";
  $("#ops-stats").innerHTML =
    tile(fmt0(im.funds_released_myr), "Funds released to rescuers (" + im.missions_funded + " missions)") +
    tile(fmt0(im.open_escrow_myr), "Held in escrow (" + im.missions_open + " open missions)") +
    tile(fmt0(im.platform_fees_earned_myr), "Platform revenue (fees, tips, FurKeep, sponsors)") +
    tile(String(q.pending_applications), "Applications awaiting review", q.pending_applications > 0) +
    tile(String(q.pending_donations), "Donations held for review", q.pending_donations > 0);
}

function renderBuckets(totals) {
  const host = $("#ops-buckets");
  if (!host) return;
  host.innerHTML = Object.keys(BUCKET_LABELS).map((k) => {
    const b = totals[k] || { in: 0, out: 0, balance: 0 };
    return '<div class="bucket"><span>' + BUCKET_LABELS[k] + "</span><strong>" + fmt(b.balance) + '</strong><span class="hint">in ' + fmt0(b.in) + " · out " + fmt0(b.out) + "</span></div>";
  }).join("");
}

function renderLedger(entries) {
  const rows = (entries || []).map((e) =>
    "<tr><td>" + esc(shortTime(e.ts)) + "</td><td>" + esc(e.bucket) + "</td><td>" + (e.direction === "in" ? '<span class="in">+</span>' : '<span class="out">−</span>') + "</td>" +
    '<td class="num">' + fmt(e.amount_myr) + "</td><td>" + esc(e.mission_id || "—") + "</td><td>" + esc(e.note || "") + "</td></tr>").join("");
  $("#ops-ledger-table").innerHTML =
    '<thead><tr><th>When</th><th>Bucket</th><th>Dir</th><th class="num">Amount</th><th>Mission</th><th>Note</th></tr></thead><tbody>' +
    (rows || '<tr><td colspan="6" class="hint">No ledger entries yet.</td></tr>') + "</tbody>";
}

function renderPayouts(data) {
  const t = data.totals || {};
  $("#ops-payout-totals").innerHTML =
    '<span class="pill">' + (t.count || 0) + ' simulated payouts</span><span class="pill">' + fmt(t.payouts_myr || 0) + ' to rescuers</span><span class="pill">' + fmt(t.platform_fees_myr || 0) + " success fees</span>";
  const rows = (data.payouts || []).map((p) =>
    "<tr><td><strong>" + esc(p.pet_name || "—") + '</strong><br><span class="hint">' + esc(p.mission_id || "") + " · " + esc(p.rescuer_name || "") + "</span></td>" +
    '<td class="num">' + fmt(p.released_myr) + "</td><td class=\"num\">" + fmt(p.platform_fee_myr) + "</td><td class=\"num\"><strong>" + fmt(p.payout_myr) + "</strong></td>" +
    '<td><span class="chip chip-ok">' + esc(p.status || "simulated_paid") + '</span><br><span class="hint">' + esc(p.ref || "") + "</span></td></tr>").join("");
  $("#ops-payouts-table").innerHTML =
    '<thead><tr><th>Mission / rescuer</th><th class="num">Released</th><th class="num">5% fee</th><th class="num">Payout</th><th>Status / ref</th></tr></thead><tbody>' +
    (rows || '<tr><td colspan="5" class="hint">No payouts yet. Fully fund a mission to trigger a simulated payout.</td></tr>') + "</tbody>";
}

function renderApplications(data) {
  const host = $("#ops-applications");
  const items = data.items || [];
  if (!items.length) {
    host.innerHTML = '<div class="empty-list">No ' + esc(state.appsStatus) + " applications. New rescuer submissions appear here after Fraud Shield screening.</div>";
    return;
  }
  host.innerHTML = items.map((a) => {
    const tier = a.tier || "allow";
    const m = a.mission;
    const reasons = (a.reasons || []).slice(0, 4).map((r) => "<li>" + esc(r) + "</li>").join("");
    const actions = a.status === "pending"
      ? '<div class="qi-actions"><input placeholder="Reviewer note (optional)" maxlength="300" data-note="' + esc(a.id) + '" />' +
        '<button class="btn btn-small btn-primary" data-app="' + esc(a.id) + '" data-decision="approve">Approve' + (m ? " &amp; publish" : "") + "</button>" +
        '<button class="btn btn-small btn-danger-ghost" data-app="' + esc(a.id) + '" data-decision="reject">Reject</button></div>'
      : '<div class="qi-actions"><span class="chip chip-soft">' + esc(a.status) + (a.reviewed_at ? " · " + shortTime(a.reviewed_at) : "") + "</span>" +
        (a.reviewer_note ? '<span class="hint">“' + esc(a.reviewer_note) + "”</span>" : "") + "</div>";
    const missionLine = m
      ? " · mission <strong>" + esc(m.pet_name) + "</strong> (" + esc(m.status) + " · goal " + fmt0(m.goal_myr) + (m.urgency_score ? " · urgency " + Number(m.urgency_score).toFixed(0) : "") + ")"
      : " · seeded screening record";
    return (
      '<div class="queue-item ' + esc(tier) + '">' +
        '<div class="qi-head"><span class="qi-title">' + esc(a.applicant_name) + ' <span class="hint">· ' + esc(a.org_type) + "</span></span>" +
        '<span class="chip ' + (TIER_CHIP[tier] || "chip-soft") + '">' + esc(a.decision || tier) + " · " + Number(a.risk_score).toFixed(1) + "/100</span></div>" +
        '<div class="qi-sub">' + esc(a.id) + " · " + esc(a.source) + " · " + esc(a.state || "—") + " · " + shortTime(a.created_at) + missionLine + "</div>" +
        (reasons ? '<ul class="qi-reasons">' + reasons + "</ul>" : "") +
        actions +
      "</div>"
    );
  }).join("");
}

function renderFlaggedDonations(data) {
  const host = $("#ops-flagged-donations");
  const items = data.items || [];
  if (!items.length) {
    host.innerHTML = '<div class="empty-list">No donations held for review. Trigger a hold by donating 4+ times in a minute, gifting ≥ RM 1,000, or exceeding 6× a selected donor persona\'s average gift.</div>';
    return;
  }
  host.innerHTML = items.map((d) => {
    const flags = (d.risk_flags || []).map((f) => '<span class="chip chip-danger">' + esc(FLAG_LABELS[f] || f) + "</span>").join(" ");
    return (
      '<div class="queue-item review">' +
        '<div class="qi-head"><span class="qi-title">' + esc(d.donor_name) + " · " + fmt(d.amount_myr) + (d.tip_myr > 0 ? ' <span class="hint">+ ' + fmt(d.tip_myr) + " top-up</span>" : "") + "</span>" +
        '<span class="chip chip-gold">pending review</span></div>' +
        '<div class="qi-sub">' + esc(d.ref) + " · " + esc(d.pet_name || d.mission_id) + " · " + esc(d.method) + " · " + shortTime(d.created_at) + " · mission " + esc(d.mission_status || "—") + "</div>" +
        '<div style="margin-top:7px;display:flex;gap:5px;flex-wrap:wrap">' + flags + "</div>" +
        '<div class="qi-actions"><button class="btn btn-small btn-primary" data-don="' + d.id + '" data-decision="approve">Approve &amp; clear to escrow</button>' +
        '<button class="btn btn-small btn-danger-ghost" data-don="' + d.id + '" data-decision="reject">Reject (void)</button></div>' +
      "</div>"
    );
  }).join("");
}

async function decideApplication(appId, decision) {
  const noteEl = document.querySelector('input[data-note="' + appId + '"]');
  const note = noteEl ? noteEl.value : "";
  $$('button[data-app="' + appId + '"]').forEach((b) => { b.disabled = true; });
  try {
    const res = await postJSON("/api/admin/applications/" + encodeURIComponent(appId) + "/decision", { decision, note, client_id: CLIENT_ID });
    toast(res.message);
    if (state.studio.published && state.studio.published.app && state.studio.published.app.id === appId && decision === "reject") {
      state.studio.published = null;
      renderStudio();
    }
    await loadOps();
    loadOverview();
    loadFeed(true);
    loadDigest();
  } catch (e) {
    toast(errText(e), "error");
    $$('button[data-app="' + appId + '"]').forEach((b) => { b.disabled = false; });
  }
}

async function decideDonation(donationId, decision) {
  $$('button[data-don="' + donationId + '"]').forEach((b) => { b.disabled = true; });
  try {
    const res = await postJSON("/api/admin/donations/" + donationId + "/decision", { decision, client_id: CLIENT_ID });
    toast(res.message);
    await loadOps();
    loadOverview();
    loadFeed(true);
    loadDigest();
  } catch (e) {
    toast(errText(e), "error");
    $$('button[data-don="' + donationId + '"]').forEach((b) => { b.disabled = false; });
  }
}

async function settleExpired() {
  const btn = $("#ops-settle");
  btn.disabled = true;
  try {
    const res = await postJSON("/api/admin/settle-expired", { client_id: CLIENT_ID });
    setMsg($("#ops-message"), res.message, "");
    toast(res.message);
    await loadOps();
    loadOverview();
    loadFeed(true);
  } catch (e) {
    setMsg($("#ops-message"), errText(e), "error");
  } finally {
    btn.disabled = false;
  }
}

/* ------------------------------------------------------------------ metrics */
function mline(label, value) {
  return '<div class="metric-line"><span>' + label + "</span><strong>" + value + "</strong></div>";
}

function renderMetrics(m) {
  const s = m.stall || {}, f = m.funding || {}, d = m.donor || {}, fr = m.fraud || {};
  const sm = s.main || {}, sl = s.logreg || {}, sh = s.heuristic || {}, st = s.temporal_holdout || {};
  const fm = f.main || {}, fl = f.logistic_baseline || {}, ps = f.policy_simulation || {}, mc = f.monte_carlo || {};
  const dm = d.main || {}, dl = d.logistic_baseline || {}, rk = d.ranking || {}, am = d.amount || {};
  const fh = fr.hybrid || {}, fi = fr.iforest || {}, fo = fr.operating || {}, ft = fr.thresholds || {};
  $("#metrics-grid").innerHTML =
    '<div class="metric-card"><h4>Stall risk · 30% weight</h4><div class="m-name">LightGBM + text SVD (lgbm_main)</div>' +
      mline("ROC-AUC", num(sm.roc_auc, 4)) + mline("PR-AUC", num(sm.pr_auc, 4)) + mline("Brier (calibrated)", num(sm.brier, 4)) + mline("ECE (10-bin)", num(sm.ece_10bin, 4)) +
      mline("Temporal holdout AUC", num(st.roc_auc, 4)) +
      '<p class="metric-note">Beats heuristic baseline (AUC ' + num(sh.roc_auc, 3) + ") and logistic (AUC " + num(sl.roc_auc, 3) + ", ECE " + num(sl.ece_10bin, 4) + "). Validation: " + esc(s.validation || "") + ".</p></div>" +
    '<div class="metric-card"><h4>Funding · 30% weight</h4><div class="m-name">Hybrid 50% logistic + 50% LightGBM</div>' +
      mline("ROC-AUC", num(fm.roc_auc, 4)) + mline("PR-AUC", num(fm.pr_auc, 4)) + mline("Brier", num(fm.brier, 4)) +
      mline("Logistic baseline AUC", num(fl.roc_auc, 4)) +
      mline("Uplift / campaign", "+" + fmt(ps.uplift_vs_rescuer_goal_myr_per_campaign || 0)) +
      mline("Full-funding lift", "+" + num(100 * (ps.delta_full_funding_rate_vs_rescuer || 0), 1) + " pp") +
      '<p class="metric-note">Policy sim over ' + (ps.n_test_contexts || 0) + " holdout contexts. 95% bootstrap CI [" + num((ps.uplift_bootstrap_95ci_myr || [])[0], 2) + ", " + num((ps.uplift_bootstrap_95ci_myr || [])[1], 2) + "] RM. Monte Carlo (1,000 campaigns/mo): median extra " + fmt0(mc.median_extra_funds_myr || 0) + ", P(AI wins) = " + pct(mc.prob_ai_beats_baseline || 0, 0) + ".</p></div>" +
    '<div class="metric-card"><h4>Donor matching · 25% weight</h4><div class="m-name">Hybrid propensity + amount regressor</div>' +
      mline("ROC-AUC", num(dm.roc_auc, 4)) + mline("PR-AUC", num(dm.pr_auc, 4)) + mline("Brier", num(dm.brier, 4)) +
      mline("nDCG@3 (model)", num((rk.p_model || {}).ndcg_at_3, 4) + " vs pop " + num((rk.p_pop || {}).ndcg_at_3, 4)) +
      mline("Hit rate@3", pct((rk.p_model || {}).hit_rate_at_3 || 0, 1) + " vs " + pct((rk.p_pop || {}).hit_rate_at_3 || 0, 1)) +
      mline("Gift MAE (donors)", fmt(am.mae_myr_donors_only || 0) + " vs " + fmt(am.baseline_mae_myr_donors_only || 0)) +
      '<p class="metric-note">Logistic baseline AUC ' + num(dl.roc_auc, 4) + ". The live A/B digest simulator in Unit economics (below) estimates the expected-gift uplift vs popularity ranking.<\/p></div>" +
    '<div class="metric-card"><h4>Fraud Shield · 15% weight</h4><div class="m-name">0.9 supervised (LR+LGBM) + 0.1 IsolationForest</div>' +
      mline("Hybrid PR-AUC", num(fh.pr_auc, 4)) + mline("Hybrid ROC-AUC", num(fh.roc_auc, 4)) +
      mline("IsolationForest PR-AUC", num(fi.pr_auc, 4)) + mline("LGBM-only PR-AUC", num((fr.lgbm || {}).pr_auc, 4)) +
      mline("Block precision / recall", pct(fo.precision || 0, 1) + " / " + pct(fo.recall || 0, 1)) +
      mline("Block threshold", pct(ft.block_prob || 0, 1) + " · review " + pct(ft.review_prob || 0, 1)) +
      '<p class="metric-note">Base fraud rate ' + pct((fr.hybrid || {}).positive_rate || 0.0668, 2) + " over " + ((fr.hybrid || {}).n || 5000) + " applications. " + pct(ft.flagged_block_rate || 0, 2) + " of applications are auto-blocked; the review queue is shown live above.</p></div>";
}

async function loadMetrics() {
  if (state.metrics) { renderMetrics(state.metrics); return; }
  try {
    const m = await api("/api/metrics");
    state.metrics = m;
    renderMetrics(m);
  } catch (e) {
    const g = $("#metrics-grid");
    if (g) g.innerHTML = '<div class="empty-list">Metrics unavailable: ' + esc(errText(e)) + "</div>";
  }
}

/* ------------------------------------------------------------ unit economics */
const ECON_INPUT_MAP = {
  "econ-prompts": "prompts_per_user_month",
  "econ-rate": "donate_rate_per_exposure",
  "econ-gift": "avg_gift_myr",
  "econ-attach": "furkeep_attach_rate",
  "econ-hosting": "hosting_base_myr",
};

async function loadEconomics() {
  const loading = $("#econ-loading");
  const host = $("#econ-results");
  const btn = $("#econ-run");
  const params = new URLSearchParams({ active_users: String($("#econ-users").value || 1000), run_mc: "true", n_sims: "1500" });
  Object.keys(ECON_INPUT_MAP).forEach((id) => {
    const el = document.getElementById(id);
    if (el && el.value !== "") params.set(ECON_INPUT_MAP[id], el.value);
  });
  if (loading) loading.hidden = false;
  if (btn) btn.disabled = true;
  try {
    const data = await api("/api/admin/economics?" + params.toString());
    state.econ = data;
    if (!state.econDefaults) state.econDefaults = data.default_assumptions;
    if (host) host.innerHTML = economicsHtml(data);
  } catch (e) {
    if (host) host.innerHTML = '<div class="empty-list">Economics unavailable: ' + esc(errText(e)) + "</div>";
  } finally {
    if (loading) loading.hidden = true;
    if (btn) btn.disabled = false;
  }
}

function economicsHtml(data) {
  const u = data.unit_economics || {}, a = u.assumptions || {}, fr = u.funds_raised || {}, pr = u.platform_revenue || {};
  const co = u.costs || {}, mg = u.margin || {}, bc = u.baseline_comparison || {}, mc = data.monte_carlo || {}, ab = data.donor_ab || {};
  const users = data.active_users || 1000;
  const per1000 = (x) => Number(x || 0) * 1000 / users;
  const dist = (mc.distributions || {});
  const distRow = (label, key) => {
    const d = dist[key] || {};
    return "<tr><td>" + label + "</td><td>" + fmt0(d.median) + '</td><td class="hint">' + fmt0(d.p05) + " – " + fmt0(d.p95) + "</td></tr>";
  };
  const scenarioRows = (data.cost_scenarios || []).map((c) => {
    const hi = Number(c.active_users) === Number(users);
    return "<tr" + (hi ? ' class="highlight"' : "") + "><td>" + Number(c.active_users).toLocaleString() + "</td><td class='num'>" + fmt(c.infra_cost_myr) + "</td><td class='num'>" + fmt(c.cost_per_user_myr) + "</td><td class='num'>" + fmt0(c.funds_raised_myr) + "</td><td class='num'>" + fmt0(c.net_contribution_myr) + "</td><td class='num'>" + num(c.net_margin_pct, 1) + "%</td></tr>";
  }).join("");
  const il = co.inference_latency_ms || {};
  const probs = mc.probabilities || {};
  const probBar = (label, v) => '<div style="display:flex;justify-content:space-between;font-size:.8rem;font-weight:600"><span>' + label + "</span><span>" + pct(v || 0, 1) + '</span></div><div class="mc-bar"><div style="width:' + Math.max(0, Math.min(100, 100 * Number(v || 0))) + '%"></div></div>';
  return (
    '<div class="econ-summary">' +
      '<div class="econ-big good"><strong>' + fmt0(fr.total_funds_raised_myr) + "</strong><span>Total funds raised / month · " + fmt0(per1000(fr.total_funds_raised_myr)) + " per 1,000 users (" + fmt(fr.funds_raised_per_active_user_myr) + " / user)</span></div>" +
      '<div class="econ-big"><strong>' + fmt(co.total_infra_cost_myr) + "</strong><span>Hosting + inference + ops / month · " + fmt(co.cost_per_active_user_myr) + " per user · " + num(co.infra_cost_pct_of_funds_raised, 2) + "% of funds raised</span></div>" +
      '<div class="econ-big"><strong>' + fmt(pr.total_platform_revenue_myr) + "</strong><span>Platform revenue / month · " + fmt(pr.revenue_per_active_user_myr) + " per user</span></div>" +
      '<div class="econ-big good"><strong>' + fmt(mg.net_contribution_myr) + " · " + num(mg.net_margin_pct, 1) + "%</strong><span>Net contribution / month at " + users.toLocaleString() + " MAU · baseline (no AI/FurKeep/sponsors) net " + fmt(bc.net_contribution_myr) + "</span></div>" +
    "</div>" +
    '<div class="econ-cols"><div>' +
      '<h4>Funds raised — from donor intent to released ringgit</h4><table class="econ-table">' +
        "<tr><td>Gross donation intent (" + num(fr.donations_count, 0) + " donations × avg gift " + fmt(a.avg_gift_myr) + ")</td><td>" + fmt(fr.gross_donation_intent_myr) + "</td></tr>" +
        '<tr class="sub"><td>− Refunded: all-or-nothing missions that missed deadline (' + pct(1 - fr.full_funding_rate_used, 1) + " of intent)</td><td>−" + fmt(fr.refunded_unfunded_myr) + "</td></tr>" +
        '<tr class="sub"><td>= Released donations (' + pct(fr.full_funding_rate_used, 1) + " full-funding rate, AI-optimised goals)</td><td>" + fmt(fr.released_donations_myr) + "</td></tr>" +
        "<tr><td>+ FurKeep rescue pool (" + pct(a.furkeep_attach_rate, 0) + " attach × " + fmt(a.furkeep_price_myr) + " × 60%)</td><td>" + fmt(fr.furkeep_rescue_pool_myr) + "</td></tr>" +
        "<tr><td>+ Sponsor match released (" + fmt(a.sponsor_pool_per_1000_users) + " per 1,000 users × 85% pass-through)</td><td>" + fmt(fr.sponsor_match_released_myr) + "</td></tr>" +
        '<tr class="total"><td>Total funds raised for rescues</td><td>' + fmt(fr.total_funds_raised_myr) + "</td></tr>" +
      "</table>" +
      '<h4 style="margin-top:18px">PawPulse platform P&amp;L / month</h4><table class="econ-table">' +
        "<tr><td>Success fee (" + pct(a.success_fee_rate, 0) + " of released donations only)</td><td>" + fmt(pr.success_fee_myr) + "</td></tr>" +
        "<tr><td>Optional donor top-ups (" + pct(a.donation_tip_rate, 0) + ")</td><td>" + fmt(pr.donor_tips_myr) + "</td></tr>" +
        "<tr><td>FurKeep platform share (40% of " + fmt(a.furkeep_price_myr) + ")</td><td>" + fmt(pr.furkeep_platform_myr) + "</td></tr>" +
        "<tr><td>Sponsor platform fee (15% of pool)</td><td>" + fmt(pr.sponsor_fee_myr) + "</td></tr>" +
        '<tr class="total"><td>Total platform revenue</td><td>' + fmt(pr.total_platform_revenue_myr) + "</td></tr>" +
        '<tr class="sub"><td>Hosting &amp; containers (' + co.containers + " × RM " + num(a.hosting_base_myr, 0) + " / month)</td><td>−" + fmt(co.hosting_myr) + "</td></tr>" +
        '<tr class="sub"><td>AI inference (' + num(il.total_ms_per_user, 0) + " ms per user-month incl. " + num(a.inference_headroom_multiplier, 0) + "× headroom, measured)</td><td>−RM " + Number(co.inference_myr || 0).toFixed(3) + "</td></tr>" +
        '<tr class="sub"><td>Storage &amp; media backups</td><td>−' + fmt(co.storage_media_myr) + "</td></tr>" +
        '<tr class="sub"><td>Notifications (email / WhatsApp)</td><td>−' + fmt(co.notifications_myr) + "</td></tr>" +
        '<tr class="sub"><td>Trust &amp; Safety human review</td><td>−' + fmt(co.trust_safety_myr) + "</td></tr>" +
        '<tr class="total"><td>Net infrastructure cost</td><td>−' + fmt(co.total_infra_cost_myr) + "</td></tr>" +
        '<tr class="total"><td>Net contribution (before payment fees &amp; tax)</td><td>' + fmt(mg.net_contribution_myr) + "</td></tr>" +
      "</table></div>" +
      "<div>" +
        '<h4>Monte Carlo — ' + (mc.n_sims || 0) + " simulations at " + users.toLocaleString() + " MAU</h4>" +
        '<div class="md-box">' + probBar("P(net contribution &gt; 0)", probs.prob_net_positive) + probBar("P(funds uplift vs baseline &gt; 0)", probs.prob_funds_uplift_positive) + probBar("P(net margin &gt; 80%)", probs.prob_margin_above_80pct) +
        '<table class="econ-table" style="margin-top:8px"><tr><td><strong>Distribution (RM / month)</strong></td><td><strong>Median</strong></td><td style="text-align:right"><strong>p05 – p95</strong></td></tr>' +
          distRow("Funds raised — AI", "funds_raised_ai_myr") + distRow("Funds raised — baseline", "funds_raised_baseline_myr") +
          distRow("Uplift vs baseline", "funds_uplift_vs_baseline_myr") + distRow("Platform revenue", "platform_revenue_myr") +
          distRow("Infra cost", "infra_cost_myr") + distRow("Net contribution", "net_contribution_myr") + "</table></div>" +
        '<h4 style="margin-top:16px">Cost per active user across scale</h4><table class="econ-table cost-scenarios"><tr><td><strong>MAU</strong></td><td class="num"><strong>Infra</strong></td><td class="num"><strong>/user</strong></td><td class="num"><strong>Funds</strong></td><td class="num"><strong>Net</strong></td><td class="num"><strong>Margin</strong></td></tr>' + scenarioRows + "</table>" +
        '<h4 style="margin-top:16px">Donor digest A/B — ' + (ab.n_donors || 0) + " simulated donors</h4>" +
        '<div class="md-box"><div class="metric-line"><span>Expected gift / donor — AI top-3</span><strong>' + fmt(ab.mean_expected_gift_ai_myr) + "</strong></div>" +
        '<div class="metric-line"><span>Popularity baseline</span><strong>' + fmt(ab.mean_expected_gift_popularity_myr) + "</strong></div>" +
        '<div class="metric-line"><span>Random baseline</span><strong>' + fmt(ab.mean_expected_gift_random_myr) + "</strong></div>" +
        '<div class="metric-line"><span>Expected uplift (AI vs popularity)</span><strong>+' + num(ab.expected_uplift_pct, 1) + "% · P(win)=" + pct(ab.prob_ai_beats_popularity || 1, 0) + "</strong></div>" +
        '<div class="metric-line"><span>Observed realized gift / donor</span><strong>' + fmt(ab.observed_realized_gift_ai_myr_per_donor) + " vs " + fmt(ab.observed_realized_gift_popularity_myr_per_donor) + "</strong></div>" +
        '<p class="metric-note">Bootstrap 95% CI of extra expected gifts per 1,000 donors: ' + fmt((ab.bootstrap_ci95_uplift_per_1000_donors_myr || [])[0]) + " – " + fmt((ab.bootstrap_ci95_uplift_per_1000_donors_myr || [])[1]) + ".</p></div>" +
      "</div></div>" +
    '<p class="econ-note"><strong>Measured inference latency</strong> (same registry used in training): stall feed ' + num(il.stall_feed, 1) + " ms · goal optimizer " + num(il.goal_optimizer, 1) + " ms · Fraud Shield " + num(il.fraud_shield, 1) + " ms · donor ranking batch " + num(il.donor_matching, 1) + " ms → <strong>" + num(il.total_ms_per_user, 1) + " ms per active user-month</strong>. " +
      "Model inference costs RM " + Number(co.inference_myr || 0).toFixed(3) + " / month at " + users.toLocaleString() + " MAU because PawPulse uses classical, CPU-only models (LightGBM, logistic regression, IsolationForest) — no GPU and no LLM calls in the hot path. " +
      "Payment processing fees are passed through to the donor at checkout (RM 1 + 2.9% card, RM 1 FPX) and are not a platform cost. " + esc(mg.payment_processing_note || "") + " All amounts scale linearly with MAU except containers (one per " + Number(a.users_per_container || 2500).toLocaleString() + " users). Payments in this demo are simulated.</p>"
  );
}

function resetEconomicsInputs() {
  const d = state.econDefaults || { prompts_per_user_month: 2.5, donate_rate_per_exposure: 0.0911, avg_gift_myr: 41.43, furkeep_attach_rate: 0.05, hosting_base_myr: 30 };
  const u = $("#econ-users"); if (u) u.value = "1000";
  const set = (id, v) => { const el = document.getElementById(id); if (el) el.value = String(v); };
  set("econ-prompts", d.prompts_per_user_month); set("econ-rate", d.donate_rate_per_exposure); set("econ-gift", d.avg_gift_myr);
  set("econ-attach", d.furkeep_attach_rate); set("econ-hosting", d.hosting_base_myr);
  loadEconomics();
}

function initOps() {
  const rf = $("#ops-refresh");
  if (rf) rf.addEventListener("click", () => { state.metrics = null; loadOps(); loadOverview(); });
  const se = $("#ops-settle");
  if (se) se.addEventListener("click", settleExpired);
  $$("#apps-filter .seg").forEach((b) => b.addEventListener("click", () => {
    $$("#apps-filter .seg").forEach((x) => x.classList.toggle("active", x === b));
    state.appsStatus = b.dataset.status;
    loadOps();
  }));
  const apps = $("#ops-applications");
  if (apps) apps.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-app]");
    if (b) decideApplication(b.dataset.app, b.dataset.decision);
  });
  const don = $("#ops-flagged-donations");
  if (don) don.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-don]");
    if (b) decideDonation(b.dataset.don, b.dataset.decision);
  });
  const run = $("#econ-run");
  if (run) run.addEventListener("click", loadEconomics);
  const reset = $("#econ-reset");
  if (reset) reset.addEventListener("click", resetEconomicsInputs);
}
