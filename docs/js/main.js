// The present code is developed during a contest called « HI!CKATHON » organized at the
// request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
// SPDX-License-Identifier: LGPL-3.0-or-later
//
// Entry point: loads the results, owns the global state (kept in the URL hash so any view
// can be deep-linked, e.g. #parl=UK&mode=resid&view=heatmap), wires the controls and
// re-renders the views when the state changes.
import { loadResults, topicsOf, parlsOf, slopesFor } from "./data.js";
import * as V from "./views.js";
import { initPitch } from "./pitch.js";
import { parlLabel, hideTip } from "./util.js";

const state = { parl: "ALL", mode: "resid", theme: null, view: null, pitch: false, scene: 1 };
const ctx = { state, R: null, topics: [], parls: [] };
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ URL hash state
function parseHash() {
  const h = decodeURIComponent(location.hash.replace(/^#/, ""));
  if (!h) return {};
  if (!h.includes("=")) return { view: h };
  const p = new URLSearchParams(location.hash.replace(/^#/, ""));
  const out = {};
  ["parl", "mode", "theme", "view"].forEach((k) => { if (p.has(k)) out[k] = p.get(k); });
  if (p.has("pitch")) out.pitch = p.get("pitch") === "1";
  if (p.has("scene")) out.scene = parseInt(p.get("scene"), 10) || 1;
  return out;
}
function sanitize(patch) {
  const out = { ...patch };
  if ("parl" in out && !["ALL", ...ctx.parls].includes(out.parl)) delete out.parl;
  if ("mode" in out && !["raw", "resid"].includes(out.mode)) delete out.mode;
  if ("theme" in out && !ctx.topics.includes(out.theme)) delete out.theme;
  if ("view" in out && !document.querySelector(`section[data-view="${CSS.escape(out.view)}"]`)) delete out.view;
  return out;
}
function writeHash() {
  const p = new URLSearchParams();
  p.set("parl", state.parl); p.set("mode", state.mode);
  if (state.theme) p.set("theme", state.theme);
  if (state.view) p.set("view", state.view);
  if (state.pitch) { p.set("pitch", "1"); p.set("scene", String(state.scene)); }
  history.replaceState(null, "", `#${p.toString()}`);
}

// ------------------------------------------------------------------ rendering
const VIEWS = [V.renderHero, V.renderRanking, V.renderHeatmap, V.renderDecomp, V.renderCountries,
  V.renderExplorer, V.renderRobust, V.renderMethod];
function renderAll(animate = true) {
  hideTip();
  VIEWS.forEach((fn) => {
    try { fn(ctx, animate); } catch (err) { console.warn(`[observatory] ${fn.name} failed:`, err); }
  });
}
function syncControls() {
  $("ctl-parl").value = state.parl;
  document.querySelectorAll("button[data-mode]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode)));
  document.querySelectorAll("select.theme-select").forEach((s) => { s.value = state.theme; });
}
/** Update the state, the URL and the views. */
function setState(patch, { animate = true, render = true } = {}) {
  const clean = sanitize(patch);
  const changed = Object.keys(clean).some((k) => state[k] !== clean[k]);
  Object.assign(state, clean);
  writeHash();
  syncControls();
  if (render && changed) renderAll(animate);
}
ctx.setState = setState;
ctx.renderAll = renderAll;

// ------------------------------------------------------------------ controls
function initControls() {
  const sel = $("ctl-parl");
  sel.innerHTML = ["ALL", ...ctx.parls].map((p) => `<option value="${p}">${parlLabel(p)}</option>`).join("");
  sel.addEventListener("change", () => setState({ parl: sel.value }));
  document.querySelectorAll("button[data-mode]").forEach((b) =>
    b.addEventListener("click", () => setState({ mode: b.dataset.mode })));
  document.querySelectorAll("select.theme-select").forEach((s) => {
    s.innerHTML = ctx.topics.map((t) => `<option value="${t.replace(/"/g, "&quot;")}">${t}</option>`).join("");
    s.addEventListener("change", () => setState({ theme: s.value }));
  });
  V.initHeatPlayer(() => { try { V.renderHeatmap(ctx, true); } catch (e) { console.warn(e); } });
  window.addEventListener("hashchange", () => {
    const p = sanitize(parseHash());
    if (Object.keys(p).length) setState(p);
  });
  // scroll-spy: keep `view` in the URL and highlight the table of contents
  const links = new Map([...document.querySelectorAll(".toc a")].map((a) => [a.getAttribute("href").slice(1), a]));
  const io = new IntersectionObserver((entries) => {
    if (state.pitch) return;
    entries.forEach((en) => {
      if (!en.isIntersecting) return;
      const v = en.target.dataset.view;
      state.view = v; writeHash();
      links.forEach((a, k) => a.classList.toggle("active", k === v));
    });
  }, { rootMargin: "-45% 0px -50% 0px" });
  document.querySelectorAll("main > section[data-view]").forEach((s) => io.observe(s));
  // re-render on width changes (debounced, no animation)
  let lastW = window.innerWidth, lastH = window.innerHeight, t = null;
  window.addEventListener("resize", () => {
    if (window.innerWidth === lastW && (!state.pitch || window.innerHeight === lastH)) return;
    lastW = window.innerWidth; lastH = window.innerHeight;
    clearTimeout(t); t = setTimeout(() => renderAll(false), 150);
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => renderAll(false));
}

// ------------------------------------------------------------------ boot
async function boot() {
  let loaded;
  try { loaded = await loadResults(); } catch (err) {
    $("main").insertAdjacentHTML("afterbegin", `<p class="na">Results could not be loaded (${err.message}).</p>`);
    return;
  }
  ctx.R = loaded.R; ctx.topics = topicsOf(ctx.R); ctx.parls = parlsOf(ctx.R);
  ctx.isMock = loaded.isMock;
  $("mock-badge").hidden = !loaded.isMock;
  if (loaded.isMock) document.title = "MOCK · Emotion Observatory";
  // default theme: the fastest-rising theme across all parliaments
  const pooled = [...slopesFor(ctx.R, "ALL").values()].sort((a, b) => b.slope_per_decade - a.slope_per_decade);
  state.theme = pooled.length ? pooled[0].topic : ctx.topics[0];
  initControls();
  const fromHash = sanitize(parseHash());
  const wantPitch = fromHash.pitch; delete fromHash.pitch;
  Object.assign(state, fromHash);
  writeHash(); syncControls();
  renderAll(true);
  const pitch = initPitch(ctx);
  if (wantPitch) pitch.enter(state.scene);
  else if (state.view && state.view !== "hero") {
    const sec = document.querySelector(`section[data-view="${CSS.escape(state.view)}"]`);
    if (sec) requestAnimationFrame(() => sec.scrollIntoView({ behavior: "auto" }));
  }
}
boot();
