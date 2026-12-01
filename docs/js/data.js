// The present code is developed during a contest called « HI!CKATHON » organized at the
// request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
// SPDX-License-Identifier: LGPL-3.0-or-later
//
// Loading of the aggregated results (data/results.json) and
// the few client-side derivations the views need. Every derived number is a weighted mean
// or a ratio of numbers already present in the JSON; nothing is invented.

import { parlShort } from "./util.js";

const REAL = "data/results.json";
export const MIN_CELL = 30; // cells with fewer speeches are hidden (privacy + noise)

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

/** Load the aggregated results. */
export async function loadResults() {
  const R = await getJSON(REAL);
  const isMock = !!(R.meta && R.meta.mock);
  return { R, isMock, source: REAL };
}

/** True if the key exists and is a non-empty list (or object for meta). */
export const has = (R, key) =>
  R && R[key] !== undefined && R[key] !== null && (!Array.isArray(R[key]) || R[key].length > 0);

export function topicsOf(R) {
  if (R.meta && Array.isArray(R.meta.topics) && R.meta.topics.length) return R.meta.topics;
  const s = new Set();
  (R.topic_slopes || []).forEach((r) => s.add(r.topic));
  return [...s];
}
export function parlsOf(R) {
  if (R.meta && Array.isArray(R.meta.parliaments) && R.meta.parliaments.length) return R.meta.parliaments;
  const s = new Set();
  (R.heatmap || []).forEach((r) => s.add(r.parliament));
  return [...s];
}

/** Slopes for one parliament ("ALL" = pooled), as a Map topic -> record. */
export function slopesFor(R, parl) {
  const m = new Map();
  (R.topic_slopes || []).forEach((r) => { if (r.parliament === parl) m.set(r.topic, r); });
  return m;
}

/**
 * Heatmap grid for a parliament scope. For "ALL", cells are speech-weighted means over the
 * parliaments that sit that year. Two values per cell:
 *  - raw: mean E (E is already z-scored within parliament);
 *  - beyond: "beyond the topic" = e_raw_mean minus the theme's own speech-weighted average in
 *    the same parliament (over the published cells), i.e. the theme × parliament level that the
 *    main model absorbs with its fixed effects. What is left is the theme's drift over time,
 *    the quantity whose slope the ranking reports.
 * (e_resid_mean is net of parliament×year shocks, which also removes the common rise; it
 * matches the stricter "relative" specification and is shown in tooltips only.)
 * Cells with n < MIN_CELL are flagged hidden.
 */
export function heatGrid(R, parl, topics) {
  const rows = (R.heatmap || []).filter((r) => (parl === "ALL" || r.parliament === parl) && r.n >= MIN_CELL);
  // theme × parliament level (speech-weighted mean of raw E over the published cells)
  const lvl = new Map();
  rows.forEach((r) => {
    if (r.e_raw_mean === null || r.e_raw_mean === undefined) return;
    const k = `${r.topic}|${r.parliament}`;
    const a = lvl.get(k) || { s: 0, n: 0 };
    a.s += r.e_raw_mean * r.n; a.n += r.n; lvl.set(k, a);
  });
  const acc = new Map();
  rows.forEach((r) => {
    const k = `${r.topic}|${r.year}`;
    const a = acc.get(k) || { sRaw: 0, nRaw: 0, sBey: 0, sRes: 0, nRes: 0, n: 0, parls: [] };
    if (r.e_raw_mean !== null && r.e_raw_mean !== undefined) {
      const L = lvl.get(`${r.topic}|${r.parliament}`);
      a.sRaw += r.e_raw_mean * r.n; a.nRaw += r.n;
      a.sBey += (r.e_raw_mean - L.s / L.n) * r.n;
    }
    if (r.e_resid_mean !== null && r.e_resid_mean !== undefined) { a.sRes += r.e_resid_mean * r.n; a.nRes += r.n; }
    a.n += r.n; a.parls.push(r.parliament);
    acc.set(k, a);
  });
  const years = [...new Set((R.heatmap || []).filter((r) => parl === "ALL" || r.parliament === parl).map((r) => r.year))].sort((a, b) => a - b);
  const cells = [];
  topics.forEach((t) => {
    years.forEach((y) => {
      const a = acc.get(`${t}|${y}`);
      if (!a) { cells.push({ topic: t, year: y, n: 0, raw: null, beyond: null, resid: null, hidden: true }); return; }
      cells.push({
        topic: t, year: y, n: a.n, parls: a.parls, hidden: false,
        raw: a.nRaw ? a.sRaw / a.nRaw : null,
        beyond: a.nRaw ? a.sBey / a.nRaw : null,
        resid: a.nRes ? a.sRes / a.nRes : null,
      });
    });
  });
  return { years, cells };
}

/** Time series of one theme in one parliament scope: [{year, raw, beyond, n}] (visible cells). */
export function themeSeries(R, theme, parl, topics) {
  const g = heatGrid(R, parl, topics);
  return g.cells.filter((c) => c.topic === theme && !c.hidden);
}

/** Decomposition rows keyed by parliament. */
export function decompMap(R) {
  const m = new Map();
  (R.decomposition || []).forEach((r) => m.set(r.parliament, r));
  return m;
}

/** Robustness checks for a theme, in a stable display order with readable labels. */
export const CHECK_LABEL = {
  alt_E_valence_abs: "Index: |valence − 0.5|",
  alt_E_pc1: "Index: 1st principal component",
  relative_parl_year_fe: "+ parliament×year effects (relative)",
  placebo_permuted_years: "Placebo: years shuffled",
  high_conf_topics: "High-confidence themes only",
  twoway_cluster: "Two-way clustered errors",
  no_controls: "No speech-form controls",
};
export function checkLabel(c) {
  if (CHECK_LABEL[c]) return CHECK_LABEL[c];
  if (c.startsWith("loo_")) return `Without ${parlShort(c.slice(4))}`;
  return c.replace(/_/g, " ");
}
export function checkGroup(c) {
  if (c.startsWith("alt_E")) return "Index";
  if (c.startsWith("loo_")) return "Sample";
  if (c.startsWith("placebo")) return "Placebo";
  return "Model";
}
const GROUP_ORDER = ["Index", "Sample", "Model", "Placebo"];
export function robustFor(R, theme) {
  return (R.robustness || [])
    .filter((r) => r.topic === theme)
    .sort((a, b) => GROUP_ORDER.indexOf(checkGroup(a.check)) - GROUP_ORDER.indexOf(checkGroup(b.check)));
}

export function headline(R, id) {
  return (R.headlines || []).find((h) => h.id === id) || null;
}
