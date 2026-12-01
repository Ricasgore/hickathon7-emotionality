// The present code is developed during a contest called « HI!CKATHON » organized at the
// request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
// SPDX-License-Identifier: LGPL-3.0-or-later
//
// Pitch mode for the 180-second video: full screen, large type, 6 scenes navigated with
// the arrow keys. Each scene shows one section and may run a short scripted timeline
// (e.g. raw -> beyond-the-topic morph). Every caption is built from the results JSON.
import { slopesFor } from "./data.js";
import { parlIn, parlShort, sgn, isSig } from "./util.js";

const $ = (id) => document.getElementById(id);

/** Build the scene list from the data (contrasting parliaments, top theme...). */
function buildScenes(ctx) {
  const { R, parls, topics } = ctx;
  const pooled = [...slopesFor(R, "ALL").values()].sort((a, b) => b.slope_per_decade - a.slope_per_decade);
  const top = pooled[0];
  const nRise = (p) => [...slopesFor(R, p).values()].filter((r) => isSig(r) && r.slope_per_decade > 0).length;
  const byRise = parls.filter((p) => slopesFor(R, p).size).sort((a, b) => nRise(b) - nRise(a));
  const pA = byRise[0], pB = byRise[byRise.length - 1];
  const h1 = (R.headlines || [])[0];
  const nHot = top ? parls.filter((p) => { const r = slopesFor(R, p).get(top.topic); return r && isSig(r) && r.slope_per_decade > 0; }).length : 0;
  const nParl = top ? parls.filter((p) => slopesFor(R, p).get(top.topic)).length : 0;
  return [
    { view: "hero", patch: { parl: "ALL", mode: "resid" }, caption: "" },
    { view: "heatmap", patch: { parl: "ALL", mode: "raw" },
      caption: "Raw: some themes are always hotter than others.",
      steps: [{ at: 4000, patch: { mode: "resid" }, caption: "Beyond the topic: remove what each theme normally scores in each parliament. Left to right, the same themes get hotter." }] },
    { view: "ranking", patch: { parl: "ALL", mode: "resid" },
      caption: h1 ? h1.text : "",
      steps: [pA && { at: 6000, patch: { parl: pA }, caption: `${cap(parlIn(pA))}: ${nRise(pA)} of ${topics.length} themes heat up significantly.` },
        pB && pB !== pA && { at: 12000, patch: { parl: pB }, caption: `${cap(parlIn(pB))}: ${nRise(pB)} of ${topics.length}. Same method, very different chambers.` }].filter(Boolean) },
    { view: "decomposition", patch: { parl: "ALL" }, caption: "" }, // the section's own caption already says it
    { view: "countries", patch: { parl: "ALL", mode: "resid", theme: top ? top.topic : undefined },
      caption: top ? `${top.topic}: ${sgn(top.slope_per_decade)} SD per decade overall, significantly rising in ${nHot} of ${nParl} chambers.` : "" },
    { view: "usecase", patch: { parl: "ALL" }, caption: "" },
  ];
}
const cap = (s) => s[0].toUpperCase() + s.slice(1);

export function initPitch(ctx) {
  const { state, setState } = ctx;
  let scenes = buildScenes(ctx);
  let timers = [];
  const clearTimers = () => { timers.forEach(clearTimeout); timers = []; };
  const caption = (txt) => { const el = $("pitch-caption"); el.textContent = txt || ""; el.hidden = !txt; };

  function show(i) {
    clearTimers();
    const n = scenes.length;
    const k = Math.max(1, Math.min(n, i));
    const sc = scenes[k - 1];
    document.querySelectorAll("main > section").forEach((s) => s.classList.toggle("scene-active", s.dataset.view === sc.view));
    document.body.classList.toggle("show-player", false);
    const patch = Object.fromEntries(Object.entries(sc.patch).filter(([, v]) => v !== undefined));
    setState({ ...patch, scene: k, view: sc.view }, { render: false });
    ctx.renderAll(true);
    caption(sc.caption);
    $("pitch-bar").style.width = `${(100 * k) / n}%`;
    $("pitch-count").textContent = `Scene ${k} / ${n}`;
    (sc.steps || []).forEach((st) => timers.push(setTimeout(() => { setState(st.patch); caption(st.caption); }, st.at)));
  }
  function enter(i = 1) {
    scenes = buildScenes(ctx);
    state.pitch = true;
    document.body.classList.add("pitch");
    $("pitch-ui").hidden = false;
    const el = document.documentElement;
    if (el.requestFullscreen && !document.fullscreenElement) el.requestFullscreen().catch(() => {});
    show(i);
    $("pitch-next").focus({ preventScroll: true });
  }
  function exit() {
    clearTimers();
    state.pitch = false;
    document.body.classList.remove("pitch", "show-player");
    $("pitch-ui").hidden = true; caption("");
    document.querySelectorAll("main > section").forEach((s) => s.classList.remove("scene-active"));
    if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(() => {});
    setState({}, { render: false });
    ctx.renderAll(false);
    const sec = document.querySelector(`section[data-view="${state.view}"]`);
    if (sec) sec.scrollIntoView({ behavior: "auto" });
    $("ctl-pitch").focus({ preventScroll: true });
  }
  const next = () => show(state.scene + 1);
  const prev = () => show(state.scene - 1);

  $("ctl-pitch").addEventListener("click", () => enter(1));
  $("pitch-next").addEventListener("click", next);
  $("pitch-prev").addEventListener("click", prev);
  $("pitch-exit").addEventListener("click", exit);
  document.addEventListener("fullscreenchange", () => {
    // leaving full screen with the browser's own Esc keeps pitch mode; a second Esc exits
    if (state.pitch) setTimeout(() => ctx.renderAll(false), 120);
  });
  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (["INPUT", "SELECT", "TEXTAREA"].includes(tag) || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "p" || e.key === "P") { e.preventDefault(); state.pitch ? exit() : enter(1); return; }
    if (!state.pitch) return;
    if (["ArrowRight", "PageDown"].includes(e.key) || (e.key === " " && tag !== "BUTTON")) { e.preventDefault(); next(); }
    else if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); prev(); }
    else if (e.key === "Escape") { e.preventDefault(); exit(); }
    else if (/^[1-9]$/.test(e.key)) { e.preventDefault(); show(+e.key); }
  });
  return { enter, exit, show };
}
