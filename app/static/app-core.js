/* PawPulse frontend — core helpers, API client, avatars, tabs, overview. Vanilla JS, no build step. */
"use strict";

/* ------------------------------------------------------------------ helpers */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ESC_MAP[c]);
const fmt = (n) => "RM " + Number(n || 0).toLocaleString("en-MY", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmt0 = (n) => "RM " + Number(n || 0).toLocaleString("en-MY", { maximumFractionDigits: 0 });
const pct = (x, d = 1) => (100 * Number(x || 0)).toFixed(d) + "%";
const pctNum = (p, d = 1) => Number(p || 0).toFixed(d) + "%";
const num = (v, d = 3) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function timeAgo(iso) {
  if (!iso) return "";
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "";
  const s = Math.max(0, Math.floor((Date.now() - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return Math.floor(s / 86400) + "d ago";
}
function shortTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16);
  return d.toLocaleString("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
}
function ageLabel(months) {
  const m = Number(months || 0);
  if (m < 12) return Math.round(m) + " mo";
  const y = Math.floor(m / 12);
  const r = Math.round(m % 12);
  return r ? y + "y " + r + "m" : y + "y";
}
function toast(message, type = "ok") {
  const wrap = $("#toast-wrap");
  if (!wrap) return;
  const el = document.createElement("div");
  el.className = "toast" + (type === "error" ? " error" : "");
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .3s"; }, 4200);
  setTimeout(() => el.remove(), 4600);
}
function setMsg(el, text, cls = "") {
  if (!el) return;
  el.className = "form-message" + (cls ? " " + cls : "");
  el.textContent = text || "";
}

/* ------------------------------------------------------------- API + nonces */
const CLIENT_ID = (() => {
  let id = null;
  try { id = localStorage.getItem("pp_client_id"); } catch (e) { /* private mode */ }
  if (!id) {
    id = "web-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);
    try { localStorage.setItem("pp_client_id", id); } catch (e) { /* ignore */ }
  }
  return id;
})();

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }
  if (!res.ok) {
    const err = new Error((data && data.detail) || "Request failed (" + res.status + ")");
    err.status = res.status;
    err.code = data && data.code;
    err.details = (data && data.details) || {};
    throw err;
  }
  return data;
}
function postJSON(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

const nonceCache = {};
async function ensureNonce(form) {
  const c = nonceCache[form];
  if (c && Date.now() - c.ts < 60000) return c.token;
  const r = await api("/api/security/nonce?form=" + encodeURIComponent(form));
  nonceCache[form] = { token: r.token, ts: Date.now() };
  return r.token;
}
function prefetchNonce(form) {
  setTimeout(() => { delete nonceCache[form]; ensureNonce(form).catch(() => {}); }, 60);
}
async function securedPost(url, form, body) {
  let attempt = 0;
  for (;;) {
    const token = await ensureNonce(form);
    try {
      const r = await postJSON(url, Object.assign({ client_id: CLIENT_ID, nonce: token }, body));
      delete nonceCache[form];
      prefetchNonce(form);
      return r;
    } catch (e) {
      if (e.status === 403 && e.code === "too_fast" && attempt === 0) {
        delete nonceCache[form];
        attempt += 1;
        await sleep(1100);
        continue;
      }
      if (e.status === 403) delete nonceCache[form];
      throw e;
    }
  }
}
function errText(e) {
  if (!e) return "Something went wrong.";
  const d = e.details && e.details.field ? " (" + e.details.field + ")" : "";
  return (e.message || "Request failed") + d;
}

/* ------------------------------------------------------------ SVG pet avatars */
const COATS = [[233, 150, 74], [141, 153, 166], [233, 207, 168], [116, 94, 82], [201, 122, 90], [176, 140, 110], [210, 170, 120]];
function hashStr(s) {
  let h = 2166136261;
  for (const ch of String(s || "paw")) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619) >>> 0; }
  return h >>> 0;
}
function petSvg(pet) {
  const isDog = Number(pet.species) === 1;
  const hue = pet.art && typeof pet.art.hue === "number" ? pet.art.hue : hashStr(pet.id || pet.pet_name) % 360;
  const bg1 = "hsl(" + hue + ", 58%, 92%)";
  const bg2 = "hsl(" + ((hue + 26) % 360) + ", 62%, 83%)";
  const [r, g, b] = COATS[hashStr(pet.id || pet.pet_id || pet.pet_name) % COATS.length];
  const coat = "rgb(" + r + "," + g + "," + b + ")";
  const dark = "rgb(" + Math.round(r * 0.52) + "," + Math.round(g * 0.52) + "," + Math.round(b * 0.52) + ")";
  const light = "rgb(" + Math.round(r + (255 - r) * 0.42) + "," + Math.round(g + (255 - g) * 0.42) + "," + Math.round(b + (255 - b) * 0.42) + ")";
  const ink = "#2a2522";
  let inner = "";
  if (!isDog) {
    inner =
      '<polygon points="31,54 26,20 54,37" fill="' + coat + '"/>' +
      '<polygon points="89,54 94,20 66,37" fill="' + coat + '"/>' +
      '<polygon points="34,46 31,29 47,39" fill="#f3a9a0"/>' +
      '<polygon points="86,46 89,29 73,39" fill="#f3a9a0"/>' +
      '<ellipse cx="60" cy="68" rx="34" ry="29" fill="' + coat + '"/>' +
      '<path d="M52 44 l4 8 M60 41 l0 9 M68 44 l-4 8" stroke="' + dark + '" stroke-width="3" stroke-linecap="round" opacity=".5" fill="none"/>' +
      '<ellipse cx="47" cy="66" rx="5.2" ry="6.8" fill="' + ink + '"/><ellipse cx="73" cy="66" rx="5.2" ry="6.8" fill="' + ink + '"/>' +
      '<circle cx="48.8" cy="63.6" r="1.9" fill="#fff"/><circle cx="74.8" cy="63.6" r="1.9" fill="#fff"/>' +
      '<ellipse cx="38" cy="80" rx="4.6" ry="2.4" fill="#f4a49a" opacity=".55"/><ellipse cx="82" cy="80" rx="4.6" ry="2.4" fill="#f4a49a" opacity=".55"/>' +
      '<path d="M56.5 74.5 L63.5 74.5 L60 78.5 Z" fill="#e8786a"/>' +
      '<path d="M60 78.5 q -4 5.5 -8.5 2 M60 78.5 q 4 5.5 8.5 2" stroke="' + dark + '" stroke-width="1.8" fill="none" stroke-linecap="round"/>' +
      '<path d="M39 75 L21 71 M39 79 L22 82 M81 75 L99 71 M81 79 L98 82" stroke="' + dark + '" stroke-width="1.4" opacity=".45" stroke-linecap="round"/>';
  } else {
    inner =
      '<ellipse cx="29" cy="63" rx="13" ry="24" fill="' + dark + '" transform="rotate(14 29 63)"/>' +
      '<ellipse cx="91" cy="63" rx="13" ry="24" fill="' + dark + '" transform="rotate(-14 91 63)"/>' +
      '<ellipse cx="60" cy="64" rx="32" ry="30" fill="' + coat + '"/>' +
      '<ellipse cx="47" cy="62" rx="12" ry="11" fill="' + dark + '" opacity=".22"/>' +
      '<ellipse cx="60" cy="79" rx="19" ry="13" fill="' + light + '"/>' +
      '<ellipse cx="46" cy="61" rx="4.8" ry="5.8" fill="' + ink + '"/><ellipse cx="74" cy="61" rx="4.8" ry="5.8" fill="' + ink + '"/>' +
      '<circle cx="47.6" cy="58.8" r="1.8" fill="#fff"/><circle cx="75.6" cy="58.8" r="1.8" fill="#fff"/>' +
      '<ellipse cx="60" cy="72.5" rx="6.2" ry="4.6" fill="' + ink + '"/>' +
      '<path d="M60 77 q -5 6 -9 2 M60 77 q 5 6 9 2" stroke="' + dark + '" stroke-width="1.9" fill="none" stroke-linecap="round"/>' +
      '<ellipse cx="60" cy="85" rx="4.2" ry="5.2" fill="#f08a8a"/>';
  }
  return (
    '<svg viewBox="0 0 120 120" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">' +
    '<rect x="0" y="0" width="120" height="120" rx="20" fill="' + bg1 + '"/>' +
    '<circle cx="96" cy="20" r="34" fill="' + bg2 + '" opacity=".75"/>' +
    '<circle cx="14" cy="108" r="30" fill="' + bg2 + '" opacity=".55"/>' +
    inner + "</svg>"
  );
}
const PAW_SVG =
  '<svg viewBox="0 0 32 32" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
  '<ellipse cx="16" cy="21" rx="8" ry="6.6" fill="#fff"/>' +
  '<ellipse cx="6.6" cy="13.6" rx="3.1" ry="4" fill="#ffd9a8" transform="rotate(-18 6.6 13.6)"/>' +
  '<ellipse cx="12.2" cy="8.6" rx="3.1" ry="4.2" fill="#ffd9a8" transform="rotate(-6 12.2 8.6)"/>' +
  '<ellipse cx="19.8" cy="8.6" rx="3.1" ry="4.2" fill="#ffd9a8" transform="rotate(6 19.8 8.6)"/>' +
  '<ellipse cx="25.4" cy="13.6" rx="3.1" ry="4" fill="#ffd9a8" transform="rotate(18 25.4 13.6)"/></svg>';

/* ----------------------------------------------------------------- app state */
const STATES = ["Selangor", "Kuala Lumpur", "Pulau Pinang", "Johor", "Perak", "Melaka", "Negeri Sembilan", "Pahang", "Sabah", "Sarawak", "Kedah", "Kelantan", "Terengganu", "Putrajaya", "Labuan", "Perlis", "Other"];
const state = {
  tab: "discover",
  loaded: {},
  missionCache: {},
  feed: { status: "open", species: "", state: "", sort: "urgency", q: "", limit: 9, offset: 0, items: [], total: 0, seq: 0 },
  donors: null,
  donorId: null,
  digest: null,
  donate: null,
  studio: { payload: null, result: null, published: null },
  challenges: null,
  appsStatus: "pending",
  metrics: null,
  econ: null,
  econDefaults: null,
};

function cacheMissions(list) {
  (list || []).forEach((m) => { if (m && m.id) state.missionCache[m.id] = m; });
}
function findMission(id) {
  return (
    state.missionCache[id] ||
    (state.digest && state.digest.digest || []).map((d) => d.mission).find((m) => m && m.id === id) ||
    null
  );
}

/* ----------------------------------------------------------- overview + tabs */
async function loadOverview() {
  try {
    const o = await api("/api/overview");
    const im = o.impact;
    state.overview = o;
    const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
    set("#header-released", fmt0(im.funds_released_myr));
    set("#ov-released", fmt0(im.funds_released_myr));
    set("#ov-open", String(im.missions_open));
    set("#ov-funded", String(im.missions_funded));
    set("#ov-fees", fmt0(im.platform_fees_earned_myr));
  } catch (e) {
    toast("Could not load overview: " + errText(e), "error");
  }
}

const TAB_LOADERS = {
  discover: () => { loadOverview(); if (!state.loaded.feed) loadFeed(true); loadDigest(); },
  studio: () => { prefetchNonce("studio"); },
  community: () => { loadChallenges(); prefetchNonce("challenge"); },
  furkeep: () => { loadPremium(); prefetchNonce("premium"); },
  ops: () => { loadOps(); },
};

function switchTab(name, opts = {}) {
  if (!document.getElementById("tab-" + name)) name = "discover";
  state.tab = name;
  $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  $$(".nav-pill").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  if (!opts.fromHash) {
    try { history.replaceState(null, "", "#" + name); } catch (e) { /* ignore */ }
  }
  window.scrollTo({ top: 0, behavior: opts.silent ? "auto" : "smooth" });
  if (TAB_LOADERS[name]) TAB_LOADERS[name]();
}

function initChrome() {
  const bm = $("#brand-mark");
  if (bm) bm.innerHTML = PAW_SVG;
  const ts = $("#topline-close");
  if (ts) ts.addEventListener("click", () => { const t = $(".topline"); if (t) t.style.display = "none"; });

  const stateSel = $("#st-state");
  if (stateSel) {
    stateSel.innerHTML = STATES.map((s) => '<option value="' + esc(s) + '">' + esc(s) + "</option>").join("");
    stateSel.value = "Selangor";
  }
  const feedState = $("#state-select");
  if (feedState) {
    feedState.innerHTML = '<option value="">All states</option>' + STATES.map((s) => '<option value="' + esc(s) + '">' + esc(s) + "</option>").join("");
  }

  $$(".nav-pill").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $$("[data-go-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.goTab)));
  $$("[data-tab-link]").forEach((a) => a.addEventListener("click", (ev) => { ev.preventDefault(); switchTab(a.dataset.tabLink); }));

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") { closeDonateModal(); closeMissionModal(); }
  });
}

function init() {
  initChrome();
  initDiscover();
  initStudio();
  initCommunity();
  initPremium();
  initOps();
  const hash = (location.hash || "").replace("#", "");
  const start = ["discover", "studio", "community", "furkeep", "ops"].includes(hash) ? hash : "discover";
  switchTab(start, { fromHash: true, silent: true });
  // Warm one-time nonces early so a human submit always passes the minimum-dwell check.
  ["donate", "studio", "premium", "challenge"].forEach((f) => ensureNonce(f).catch(() => {}));
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
