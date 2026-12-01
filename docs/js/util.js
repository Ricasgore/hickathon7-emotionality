// The present code is developed during a contest called « HI!CKATHON » organized at the
// request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
// SPDX-License-Identifier: LGPL-3.0-or-later
//
// Shared helpers: labels, number formats, colours (read from CSS tokens), tooltip,
// reduced-motion handling and a resize-aware render scheduler.
import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";

export const PARL_LABEL = {
  ALL: "All parliaments",
  FR_AN: "France · National Assembly",
  FR_SEN: "France · Senate",
  US: "United States · Congress",
  UK: "United Kingdom · House of Commons",
  IT: "Italy · Parliament",
  DE: "Germany · Bundestag",
};
export const PARL_SHORT = {
  ALL: "All", FR_AN: "FR Assembly", FR_SEN: "FR Senate", US: "US Congress",
  UK: "UK Commons", IT: "Italy", DE: "Germany",
};
// Plain-language name used inside generated sentences ("In the UK, ...").
export const PARL_IN = {
  ALL: "across all parliaments", FR_AN: "in the French National Assembly",
  FR_SEN: "in the French Senate", US: "in the US Congress",
  UK: "in the UK House of Commons", IT: "in the Italian Parliament", DE: "in the Bundestag",
};
export const parlLabel = (p) => PARL_LABEL[p] || p;
export const parlShort = (p) => PARL_SHORT[p] || p;
export const parlIn = (p) => PARL_IN[p] || `in ${p}`;

/** Signed number with fixed decimals and a real minus sign: +0.12 / −0.03. */
export function sgn(x, digits = 2) {
  if (x === null || x === undefined || Number.isNaN(x)) return "–";
  const s = Math.abs(x).toFixed(digits);
  if (Number(s) === 0) return (0).toFixed(digits);
  return (x > 0 ? "+" : "−") + s;
}
export const fmtInt = (x) => (x === null || x === undefined ? "–" : Math.round(x).toLocaleString("en-US"));
export const fmtPct = (x, digits = 0) => `${(100 * x).toFixed(digits)}%`;
export function fmtP(p) {
  if (p === null || p === undefined) return "–";
  if (p < 0.001) return "p < 0.001";
  return `p = ${p.toFixed(3)}`;
}

export const reducedMotion = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** Transition duration that respects prefers-reduced-motion. */
export const dur = (ms = 600) => (reducedMotion() ? 0 : ms);

/** Read a CSS custom property from :root (colours follow light/dark theme). */
export function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
export function colors() {
  return {
    hot: token("--hot"), hotInk: token("--hot-ink"), cool: token("--cool"), coolInk: token("--cool-ink"),
    mid: token("--div-mid"), ink: token("--ink"), ink2: token("--ink-2"), grid: token("--grid"),
    ns: token("--nonsig"), surface: token("--surface"), empty: token("--empty"),
    comp: token("--comp"), line: token("--line"),
  };
}
/** Diverging blue–grey–orange scale centred on 0, symmetric limit `lim`. */
export function divergingScale(lim) {
  const c = colors();
  const interp = d3.piecewise(d3.interpolateLab, [c.cool, c.mid, c.hot]);
  return d3.scaleDiverging(interp).domain([-lim, 0, lim]).clamp(true);
}
/** Colour of a slope estimate: hot if significantly > 0, cool if < 0, grey otherwise. */
export function slopeColor(r, c = colors()) {
  if (r.p_value !== undefined && r.p_value !== null && r.p_value >= 0.05) return c.ns;
  if (r.ci_low > 0) return c.hot;
  if (r.ci_high < 0) return c.cool;
  return c.ns;
}
export const isSig = (r) => r.p_value !== null && r.p_value !== undefined && r.p_value < 0.05;

// ------------------------------------------------------------------ tooltip
const tip = () => document.getElementById("tooltip");
export function showTip(event, html) {
  const el = tip();
  el.innerHTML = html;
  el.hidden = false;
  const pad = 14;
  let x, y;
  if (event && event.clientX !== undefined && event.clientX !== 0) {
    x = event.clientX; y = event.clientY;
  } else if (event && event.target && event.target.getBoundingClientRect) {
    const b = event.target.getBoundingClientRect();
    x = b.left + b.width / 2; y = b.top;
  } else { x = 0; y = 0; }
  const w = el.offsetWidth, h = el.offsetHeight;
  let left = x + pad, top = y - h - pad;
  if (left + w > window.innerWidth - 8) left = x - w - pad;
  if (top < 8) top = y + pad;
  el.style.left = `${Math.max(8, left)}px`;
  el.style.top = `${Math.max(8, top)}px`;
}
export function hideTip() { tip().hidden = true; }
/** Attach hover + keyboard-focus tooltips to a d3 selection; html(d) builds the content. */
export function withTip(sel, html) {
  sel.on("pointerenter pointermove", (e, d) => showTip(e, html(d)))
    .on("pointerleave blur", hideTip)
    .on("focus", (e, d) => showTip(e, html(d)));
}

/** Write a short text alternative for a chart (visually hidden, read by screen readers). */
export function setAlt(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}
/** Replace a container's content with a graceful "Not available yet" message. */
export function notAvailable(el, what = "This view") {
  el.innerHTML = `<p class="na">${what}: not available yet.</p>`;
}

/** Is the page in pitch mode (larger type)? */
export const isPitch = () => document.body.classList.contains("pitch");
/** Chart base font size in px (bigger in pitch mode, min 20 px there). */
export const fontPx = () => (isPitch() ? 26 : 13);

/** Short theme names for narrow screens and rotated labels. */
const THEME_SHORT = {
  "Economy & employment": "Economy & jobs", "Public finances": "Public finances",
  "Pensions & social": "Pensions & social", "Immigration & asylum": "Immigration",
  "Europe & sovereignty": "Europe", "Climate & energy": "Climate & energy",
  "Health & health crisis": "Health", "Institutions & democracy": "Institutions",
  "International & defence": "Intl & defence", "Digital, AI & information": "Digital & AI",
};
export const themeShort = (t) => THEME_SHORT[t] || t;
