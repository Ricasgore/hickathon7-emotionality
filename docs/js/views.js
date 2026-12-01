// The present code is developed during a contest called « HI!CKATHON » organized at the
// request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
// SPDX-License-Identifier: LGPL-3.0-or-later
//
// All the views of the observatory. Each render function takes the shared context
// ctx = {R, state, topics, parls, setState} and an `animate` flag (false on resize).
import * as d3 from "https://cdn.jsdelivr.net/npm/d3@7.9.0/+esm";
import {
  has, slopesFor, heatGrid, themeSeries, decompMap, robustFor, checkLabel, checkGroup,
  headline, MIN_CELL,
} from "./data.js";
import {
  parlLabel, parlShort, parlIn, sgn, fmtInt, fmtPct, fmtP, dur, colors, divergingScale,
  slopeColor, isSig, withTip, showTip, hideTip, setAlt, notAvailable, isPitch, fontPx, themeShort,
} from "./util.js";

const $ = (id) => document.getElementById(id);
const T = (animate) => d3.transition().duration(animate ? dur(600) : 0).ease(d3.easeCubicInOut);

/** Get (or create) the single <svg> of a chart container and size it to w × h. */
function svgIn(el, w, h, label) {
  let svg = d3.select(el).select("svg.main");
  if (svg.empty()) {
    el.innerHTML = "";
    svg = d3.select(el).append("svg").attr("class", "main");
  }
  svg.attr("width", w).attr("height", h).attr("viewBox", `0 0 ${w} ${h}`)
    .attr("font-size", fontPx());
  if (label) svg.attr("role", "img").attr("aria-label", label);
  return svg;
}
/** Get (or create) a <g> with a class inside a parent selection. */
function layer(parent, cls) {
  let g = parent.select(`g.${cls}`);
  if (g.empty()) g = parent.append("g").attr("class", cls);
  return g;
}
const charW = () => fontPx() * 0.56; // rough average glyph width for margin estimates
const widthOf = (el) => Math.max(280, el.clientWidth || el.getBoundingClientRect().width || 600);
const narrowAt = (w) => w < 620;
const sigRising = (r) => isSig(r) && r.slope_per_decade > 0;

// =====================================================================================
// 1. HERO: animated counter + one thermometer per theme
// =====================================================================================
let heroCounted = false;
export function renderHero(ctx, animate) {
  const { R, state, topics } = ctx;
  const h0 = (R.headlines || [])[0];
  const counter = $("hero-counter");
  if (h0) {
    const isInt = Number.isInteger(h0.value);
    const fmt = (v) => (isInt ? String(Math.round(v)) : v.toFixed(2));
    if (!heroCounted && animate && dur(1) > 0) {
      heroCounted = true;
      d3.select(counter).transition().duration(1400).ease(d3.easeCubicOut)
        .tween("text", () => { const i = d3.interpolateNumber(0, h0.value); return (t) => { counter.textContent = fmt(i(t)); }; });
    } else if (!heroCounted || !animate) {
      heroCounted = true; counter.textContent = fmt(h0.value);
    }
    const ofTxt = h0.unit === "themes" ? `of ${topics.length} themes heat up significantly, beyond their usual level` : h0.unit;
    $("hero-counter-of").textContent = ofTxt;
    const h2 = headline(R, "h2");
    $("hero-headline").textContent = h2 ? h2.text : h0.text;
  } else {
    counter.textContent = "–"; $("hero-headline").textContent = "Headline not available yet.";
  }
  const m = R.meta || {};
  const parls = (m.parliaments || []).map(parlShort).join(", ");
  $("hero-scope").textContent = `Based on ${fmtInt(m.n_speeches)} speeches · ${parls} · ${(m.years || []).join("–")}.`;

  // thermometers
  const el = $("thermo-chart");
  if (!has(R, "topic_slopes")) return notAvailable(el, "Thermometers");
  const sl = slopesFor(R, state.parl);
  const rows = topics.map((t) => sl.get(t)).filter(Boolean)
    .sort((a, b) => b.slope_per_decade - a.slope_per_decade);
  if (!rows.length) return notAvailable(el, "Thermometers");
  $("thermo-cap").textContent = `Within-topic trend per theme, ${parlShort(state.parl) === "All" ? "all parliaments" : parlShort(state.parl)} (SD per decade)`;
  const c = colors();
  const W = widthOf(el), fs = fontPx();
  const H = isPitch() ? Math.min(560, window.innerHeight * 0.6) : 300;
  const mb = fs * 7.6, mt = fs * 1.8;
  const svg = svgIn(el, W, H, null);
  const allSl = (R.topic_slopes || []).filter((r) => r.parliament === state.parl);
  const lo = Math.min(0, d3.min(allSl, (r) => r.slope_per_decade));
  const hi = Math.max(0.01, d3.max(allSl, (r) => r.slope_per_decade));
  const y = d3.scaleLinear().domain([lo, hi]).nice().range([H - mb, mt]);
  const x = d3.scaleBand().domain(rows.map((r) => r.topic)).range([0, W]).padding(0.3);
  const tw = Math.min(isPitch() ? 34 : 22, x.bandwidth() * 0.7);
  const vfs = Math.min(fs * 0.85, x.bandwidth() / 3.1); // value labels must fit the band
  const yTop = y.range()[1] - 4, yBot = y.range()[0];
  const g = svg.selectAll("g.thermo").data(rows, (r) => r.topic);
  const ge = g.enter().append("g").attr("class", "thermo");
  ge.append("rect").attr("class", "tube");
  ge.append("rect").attr("class", "fill");
  ge.append("circle").attr("class", "bulb");
  ge.append("text").attr("class", "val").attr("text-anchor", "middle");
  ge.append("text").attr("class", "lab muted").attr("text-anchor", "end");
  const gm = ge.merge(g);
  gm.transition(T(animate)).attr("transform", (r) => `translate(${x(r.topic) + x.bandwidth() / 2},0)`);
  gm.select(".tube").attr("x", -tw / 2).attr("width", tw).attr("y", yTop).attr("height", yBot - yTop + tw * 0.6)
    .attr("rx", tw / 2).attr("fill", c.empty).attr("stroke", c.grid);
  // the mercury rises from the zero mark (the bulb when every slope is positive)
  gm.select(".fill").attr("x", -tw / 2 + 3).attr("width", tw - 6).attr("rx", (tw - 6) / 2)
    .transition(T(animate)).duration(animate ? dur(1200) : 0)
    .attr("y", (r) => y(Math.max(0, r.slope_per_decade)))
    .attr("height", (r) => Math.max(2, Math.abs(y(r.slope_per_decade) - y(0)) + (lo === 0 ? tw * 0.6 : 0)))
    .attr("fill", (r) => slopeColor(r, c));
  gm.select(".bulb").attr("cy", yBot + tw * 0.75).attr("r", tw * 0.72)
    .transition(T(animate)).attr("fill", (r) => (lo === 0 || r.slope_per_decade < 0 ? slopeColor(r, c) : c.empty));
  gm.select(".val").attr("font-size", vfs).attr("font-weight", 700)
    .transition(T(animate)).duration(animate ? dur(1200) : 0)
    .attr("y", (r) => (r.slope_per_decade >= 0 ? y(r.slope_per_decade) - 7 : y(0) - 7))
    .text((r) => sgn(r.slope_per_decade));
  gm.select(".lab").attr("font-size", fs * 0.85)
    .attr("transform", `translate(4,${yBot + tw * 1.75 + 6}) rotate(-40)`)
    .text((r) => themeShort(r.topic));
  g.exit().remove();
  // zero line, only meaningful when some slope is negative
  let z = svg.select("line.zero");
  if (z.empty()) z = svg.append("line").attr("class", "zero");
  z.attr("x1", 0).attr("x2", W).attr("stroke-dasharray", "3 3").attr("opacity", lo < 0 ? 1 : 0)
    .transition(T(animate)).attr("y1", y(0)).attr("y2", y(0));
  withTip(gm, (r) => `<b>${r.topic}</b><br>${sgn(r.slope_per_decade)} SD per decade<br><span class="t-sub">95% CI ${sgn(r.ci_low)} to ${sgn(r.ci_high)} · ${fmtP(r.p_value)}</span>`);
  setAlt("thermo-alt", `Thermometers, ${parlLabel(state.parl)}: ` + rows.map((r) => `${r.topic} ${sgn(r.slope_per_decade)}`).join("; ") + " SD per decade.");
}

// =====================================================================================
// 2. RANKING RACE
// =====================================================================================
export function renderRanking(ctx, animate) {
  const { R, state, topics, setState } = ctx;
  const el = $("ranking-chart");
  if (!has(R, "topic_slopes")) return notAvailable(el, "Ranking");
  const sl = slopesFor(R, state.parl);
  const rows = topics.map((t) => sl.get(t)).filter(Boolean)
    .sort((a, b) => b.slope_per_decade - a.slope_per_decade);
  if (!rows.length) return notAvailable(el, `Ranking for ${parlLabel(state.parl)}`);
  const nSig = rows.filter(sigRising).length;
  const top = rows[0];
  $("ranking-title").textContent =
    `${nSig} of ${rows.length} themes heat up significantly ${parlIn(state.parl)}; ${top.topic} leads (${sgn(top.slope_per_decade)} SD per decade)`;

  const c = colors(), fs = fontPx();
  const W = widthOf(el), narrow = narrowAt(W);
  const lab = (t) => (narrow ? themeShort(t) : t);
  const ml = Math.min(W * 0.45, d3.max(rows, (r) => lab(r.topic).length) * charW() + 16);
  const mr = fs * 4.2, mt = 6, mb = fs * 3.2;
  const rowH = isPitch() ? Math.max(40, Math.min(66, (window.innerHeight * 0.6) / rows.length)) : Math.max(30, fs * 2.5);
  const H = mt + rows.length * rowH + mb;
  const svg = svgIn(el, W, H, null);
  const lo = Math.min(0, d3.min(rows, (r) => r.ci_low)), hi = Math.max(0, d3.max(rows, (r) => r.ci_high));
  const x = d3.scaleLinear().domain([lo, hi]).nice().range([ml, W - mr]);

  const ax = layer(svg, "axis").attr("transform", `translate(0,${H - mb + 6})`);
  ax.transition(T(animate)).call(d3.axisBottom(x).ticks(narrow ? 4 : 7).tickFormat((v) => sgn(v)).tickSizeOuter(0));
  ax.selectAll("text").attr("font-size", fs * 0.85);
  let xl = svg.select("text.xlabel");
  if (xl.empty()) xl = svg.append("text").attr("class", "xlabel muted").attr("text-anchor", "end");
  xl.attr("x", W - mr).attr("y", H - 2).attr("font-size", fs * 0.8).text("SD of emotionality per decade →");
  const grid = layer(svg, "grid");
  const gl = grid.selectAll("line").data(x.ticks(narrow ? 4 : 7));
  gl.enter().append("line").attr("class", "gridline").merge(gl).transition(T(animate))
    .attr("x1", (v) => x(v)).attr("x2", (v) => x(v)).attr("y1", mt).attr("y2", H - mb + 4)
    .attr("class", (v) => (v === 0 ? "zero" : "gridline"));
  gl.exit().remove();

  const g = layer(svg, "rows").selectAll("g.row").data(rows, (r) => r.topic);
  const ge = g.enter().append("g").attr("class", "row focusable").attr("tabindex", 0).attr("role", "button")
    .attr("transform", (r, i) => `translate(0,${mt + i * rowH})`).style("cursor", "pointer");
  ge.append("rect").attr("class", "hit").attr("fill", "transparent");
  ge.append("rect").attr("class", "bar");
  ge.append("line").attr("class", "ci");
  ge.append("text").attr("class", "lab").attr("text-anchor", "end").attr("dy", "0.35em");
  ge.append("text").attr("class", "val").attr("dy", "0.35em");
  const gm = ge.merge(g);
  gm.attr("aria-label", (r) => `${r.topic}: ${sgn(r.slope_per_decade)} SD per decade, 95% CI ${sgn(r.ci_low)} to ${sgn(r.ci_high)}, ${isSig(r) ? "significant" : "not significant"}. Press Enter to explore this theme.`)
    .on("click", (e, r) => setState({ theme: r.topic }))
    .on("keydown", (e, r) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setState({ theme: r.topic }); } });
  gm.transition(T(animate)).attr("transform", (r, i) => `translate(0,${mt + i * rowH})`);
  const bh = Math.max(8, rowH * 0.36);
  gm.select(".hit").attr("x", 0).attr("width", W).attr("y", 0).attr("height", rowH).attr("rx", 6)
    .attr("fill", (r) => (r.topic === state.theme ? c.empty : "transparent"));
  gm.select(".bar").attr("rx", 4).attr("y", rowH / 2 - bh / 2).attr("height", bh)
    .transition(T(animate))
    .attr("x", (r) => x(Math.min(0, r.slope_per_decade)))
    .attr("width", (r) => Math.max(1, Math.abs(x(r.slope_per_decade) - x(0))))
    .attr("fill", (r) => slopeColor(r, c));
  gm.select(".ci").attr("stroke", c.ink).attr("stroke-width", 2).attr("stroke-linecap", "round")
    .attr("y1", rowH / 2).attr("y2", rowH / 2)
    .transition(T(animate)).attr("x1", (r) => x(r.ci_low)).attr("x2", (r) => x(r.ci_high));
  gm.select(".lab").attr("x", ml - 10).attr("y", rowH / 2)
    .attr("font-weight", (r) => (r.topic === state.theme ? 700 : 400)).text((r) => lab(r.topic));
  gm.select(".val").attr("y", rowH / 2).attr("font-size", fs * 0.9).attr("font-weight", 600)
    .transition(T(animate)).attr("x", (r) => x(Math.max(r.ci_high, r.slope_per_decade)) + 6)
    .text((r) => sgn(r.slope_per_decade) + (isSig(r) ? "" : " n.s."));
  g.exit().remove();
  withTip(gm, (r) => `<b>${r.topic}</b> · ${parlShort(r.parliament)}<br>${sgn(r.slope_per_decade, 3)} SD per decade<br><span class="t-sub">95% CI ${sgn(r.ci_low, 3)} to ${sgn(r.ci_high, 3)} · ${fmtP(r.p_value)} · ${fmtInt(r.n)} speeches</span>`);
  setAlt("ranking-alt", `Ranking ${parlIn(state.parl)}, from fastest to slowest rise: ` +
    rows.map((r) => `${r.topic} ${sgn(r.slope_per_decade)}${isSig(r) ? "" : " (not significant)"}`).join("; ") + ". Units: SD per decade.");
}

// =====================================================================================
// 3. HEATMAP theme × year with Raw ↔ Beyond morph and a year player
// =====================================================================================
const heat = { cut: null, timer: null, years: [] };
export function renderHeatmap(ctx, animate) {
  const { R, state, topics } = ctx;
  const el = $("heatmap-chart");
  if (!has(R, "heatmap")) return notAvailable(el, "Heatmap");
  const { years, cells } = heatGrid(R, state.parl, topics);
  if (!years.length) return notAvailable(el, `Heatmap for ${parlLabel(state.parl)}`);
  const resid = state.mode === "resid";
  const key = resid ? "beyond" : "raw";
  $("heatmap-title").textContent = resid
    ? "Beyond the topic: once each theme's usual level is removed, what is left is its drift over time"
    : "Raw emotionality: some themes are always hotter than others";
  $("heatmap-howto").innerHTML = `<strong>How to read:</strong> rows are themes, columns are years, colour is mean emotionality (within-parliament SD; <span class="key-hot">orange</span> = hotter, blue = calmer). ` +
    (resid ? "“Beyond the topic” subtracts each theme's own average in each parliament (what the topic alone explains), leaving its drift over time. " : "“Raw” is the plain yearly mean. ") +
    (state.parl === "ALL" ? "All parliaments: speech-weighted mean of the chambers sitting that year. " : "") +
    `Cells with fewer than ${MIN_CELL} speeches are left blank.`;

  // year player state
  if (heat.years.join() !== years.join()) { heat.years = years; heat.cut = years.length - 1; stopPlay(); }
  const slider = $("heat-year");
  slider.max = years.length - 1; slider.value = heat.cut;
  $("heat-year-out").textContent = years[heat.cut];

  const c = colors(), fs = fontPx();
  const W = widthOf(el), narrow = narrowAt(W);
  const lab = (t) => (narrow ? themeShort(t) : t);
  const ml = Math.min(W * 0.4, d3.max(topics, (t) => lab(t).length) * charW() + 12);
  const mr = 4, mt = 4, mb = fs * 2.2;
  const cellH = isPitch() ? Math.max(30, Math.min(56, (window.innerHeight * 0.55) / topics.length)) : (narrow ? 20 : 26);
  const H = mt + topics.length * cellH + mb;
  const svg = svgIn(el, W, H, null);
  const x = d3.scaleBand().domain(years).range([ml, W - mr]).paddingInner(0.08);
  const y = d3.scaleBand().domain(topics).range([mt, mt + topics.length * cellH]).paddingInner(0.1);
  const vis = cells.filter((d) => !d.hidden);
  const vals = vis.flatMap((d) => [d.raw, d.beyond]).filter((v) => v !== null).map(Math.abs).sort(d3.ascending);
  const lim = Math.max(0.05, d3.quantile(vals, 0.95) || 0.5);
  const color = divergingScale(lim);

  const rl = layer(svg, "ylab").selectAll("text").data(topics);
  rl.enter().append("text").attr("text-anchor", "end").attr("dy", "0.35em").merge(rl)
    .attr("x", ml - 8).attr("y", (t) => y(t) + y.bandwidth() / 2).attr("font-size", fs * 0.9)
    .attr("font-weight", (t) => (t === state.theme ? 700 : 400)).text(lab);
  rl.exit().remove();
  const step = narrow ? 10 : 5;
  const ax = layer(svg, "axis").attr("transform", `translate(0,${mt + topics.length * cellH + 2})`);
  ax.call(d3.axisBottom(x).tickValues(years.filter((yy) => yy % step === 0)).tickSize(3).tickSizeOuter(0));
  ax.selectAll("text").attr("font-size", fs * 0.85);
  ax.select(".domain").remove();

  const rs = layer(svg, "cells").selectAll("rect.cell").data(cells, (d) => `${d.topic}|${d.year}`);
  const re = rs.enter().append("rect").attr("class", "cell").attr("rx", 2);
  const rm = re.merge(rs);
  rm.attr("x", (d) => x(d.year)).attr("y", (d) => y(d.topic)).attr("width", x.bandwidth()).attr("height", y.bandwidth())
    .attr("stroke", (d) => (d.hidden ? c.grid : "none")).attr("stroke-width", 0.5);
  rm.transition(T(animate)).duration(animate ? dur(900) : 0)
    .attr("fill", (d) => (d.hidden || d[key] === null ? c.empty : color(d[key])))
    .attr("opacity", (d, i) => (years.indexOf(d.year) <= heat.cut ? 1 : 0.07));
  rs.exit().remove();
  withTip(rm, (d) => d.hidden
    ? `<b>${d.topic}</b> · ${d.year}<br><span class="t-sub">Fewer than ${MIN_CELL} speeches: hidden</span>`
    : `<b>${d.topic}</b> · ${d.year}<br>${resid ? "Beyond the topic" : "Raw"}: <b>${sgn(d[key])}</b> SD<br><span class="t-sub">${resid ? "Raw" : "Beyond the topic"}: ${sgn(resid ? d.raw : d.beyond)} SD${d.resid !== null ? ` · vs other themes that year: ${sgn(d.resid)} SD` : ""}<br>${fmtInt(d.n)} speeches · ${d.parls.map(parlShort).join(", ")}</span>`);

  // legend
  const stops = d3.range(0, 1.0001, 0.1).map((t) => `${color(-lim + 2 * lim * t)} ${t * 100}%`).join(",");
  $("heatmap-legend").innerHTML = `<span>${sgn(-lim)} calmer</span><span class="ramp" style="background:linear-gradient(to right,${stops})"></span><span>hotter ${sgn(lim)} SD</span><span><span class="swatch"></span>fewer than ${MIN_CELL} speeches</span>`;

  // text alternative: first vs last third average per theme
  const third = Math.max(1, Math.floor(years.length / 3));
  const early = new Set(years.slice(0, third)), late = new Set(years.slice(-third));
  const avg = (t, set) => { const v = vis.filter((d) => d.topic === t && set.has(d.year) && d[key] !== null); return v.length ? d3.mean(v, (d) => d[key]) : null; };
  setAlt("heatmap-alt", `Heatmap (${resid ? "beyond the topic" : "raw"}, ${parlLabel(state.parl)}, ${years[0]}–${years[years.length - 1]}). Mean of the first vs last third of the years: ` +
    topics.map((t) => `${t} ${sgn(avg(t, early))} → ${sgn(avg(t, late))}`).join("; ") + " SD.");
}
function stopPlay() {
  if (heat.timer) { heat.timer.stop(); heat.timer = null; }
  const b = $("heat-play"); if (b) { b.textContent = "▶ Play"; b.setAttribute("aria-pressed", "false"); }
}
/** Wire the play button and slider once; `rerender` redraws the heatmap. */
export function initHeatPlayer(rerender) {
  const slider = $("heat-year"), btn = $("heat-play");
  slider.addEventListener("input", () => { stopPlay(); heat.cut = +slider.value; rerender(); });
  btn.addEventListener("click", () => {
    if (heat.timer) return stopPlay();
    if (heat.cut >= heat.years.length - 1) heat.cut = 0;
    btn.textContent = "❚❚ Pause"; btn.setAttribute("aria-pressed", "true");
    rerender();
    heat.timer = d3.interval(() => {
      if (heat.cut >= heat.years.length - 1) return stopPlay();
      heat.cut += 1; rerender();
    }, 380);
  });
}

// =====================================================================================
// 4. COMPOSITION vs WITHIN
// =====================================================================================
/** Plain-language sentence for one decomposition row (all numbers from the row). */
export function decompSentence(d) {
  const where = parlIn(d.parliament);
  const span = `${d.period_start}–${d.period_end}`;
  const tot = d.total_change, w = d.within, cp = d.composition;
  if (tot > 0 && w >= 0 && cp >= 0) {
    return `<strong>${fmtPct(w / tot)}</strong> of the rise ${where} (${sgn(tot)} SD, ${span}) is the same topics getting hotter; ${fmtPct(cp / tot)} is more time on hot topics.`;
  }
  if (tot > 0 && w > 0 && cp < 0) {
    return `${where[0].toUpperCase() + where.slice(1)}, emotionality rose by ${sgn(tot)} SD (${span}) although time moved to calmer topics (${sgn(cp)} SD): <strong>the same topics got hotter</strong> (${sgn(w)} SD).`;
  }
  if (tot < 0) {
    return `${where[0].toUpperCase() + where.slice(1)}, emotionality slightly fell (${sgn(tot)} SD, ${span}): the same topics ${w < 0 ? "cooled" : "warmed"} (${sgn(w)} SD) while the topic mix moved ${cp >= 0 ? "towards" : "away from"} hot topics (${sgn(cp)} SD).`;
  }
  return `${where[0].toUpperCase() + where.slice(1)} (${span}): total ${sgn(tot)} SD = within-topic ${sgn(w)} + composition ${sgn(cp)}.`;
}
export function renderDecomp(ctx, animate) {
  const { R, state, parls, setState } = ctx;
  const el = $("decomp-chart");
  if (!has(R, "decomposition")) { $("decomp-caption").textContent = ""; return notAvailable(el, "Decomposition"); }
  const dm = decompMap(R);
  const order = ["ALL", ...parls].filter((p) => dm.has(p));
  const rows = order.map((p) => dm.get(p));
  const focus = dm.get(state.parl) || dm.get("ALL") || rows[0];
  $("decomp-caption").innerHTML = decompSentence(focus);
  const h3 = headline(R, "h3");
  if (h3 && focus.parliament === "ALL") $("decomp-title").textContent = h3.text;
  else $("decomp-title").textContent = "The same topics get hotter, more than time shifts to hot topics";

  const c = colors(), fs = fontPx();
  const W = widthOf(el), narrow = narrowAt(W);
  const lab = (d) => `${parlShort(d.parliament) === "All" ? "All parliaments" : parlShort(d.parliament)}`;
  const ml = Math.min(W * 0.4, d3.max(rows, (d) => Math.max(lab(d).length, 11)) * charW() + 16);
  const mr = fs * 5, mt = fs * 2.6, mb = fs * 2.4;
  const rowH = isPitch() ? Math.max(54, Math.min(80, (window.innerHeight * 0.4) / rows.length)) : Math.max(42, fs * 3.3);
  const H = mt + rows.length * rowH + mb;
  const svg = svgIn(el, W, H, null);
  const ends = rows.flatMap((d) => [0, d.total_change, d.within, d.composition, d.within + d.composition,
    (d.within >= 0) === (d.composition >= 0) ? d.within + d.composition : d.within]);
  const x = d3.scaleLinear().domain(d3.extent(ends)).nice().range([ml, W - mr]);

  // legend
  const lg = layer(svg, "legend").attr("transform", `translate(${ml},${fs})`);
  const items = [{ t: "Within-topic: same topics get hotter", f: c.hot }, { t: "Composition: more time on hot topics", f: c.comp }];
  const li = lg.selectAll("g").data(narrow ? items.map((d) => ({ ...d, t: d.t.split(":")[0] })) : items);
  const lie = li.enter().append("g"); lie.append("rect"); lie.append("text");
  let lx = 0;
  lie.merge(li).each(function (d) {
    const s = d3.select(this).attr("transform", `translate(${lx},0)`);
    s.select("rect").attr("width", fs * 0.9).attr("height", fs * 0.9).attr("y", -fs * 0.8).attr("rx", 2).attr("fill", d.f);
    s.select("text").attr("x", fs * 1.4).attr("font-size", fs * 0.85).attr("class", "muted").text(d.t);
    lx += fs * 1.4 + d.t.length * charW() * 0.85 + fs * 1.6;
  });
  li.exit().remove();

  const ax = layer(svg, "axis").attr("transform", `translate(0,${H - mb + 4})`);
  ax.transition(T(animate)).call(d3.axisBottom(x).ticks(narrow ? 4 : 6).tickFormat((v) => sgn(v)).tickSizeOuter(0));
  ax.selectAll("text").attr("font-size", fs * 0.85);
  let zl = svg.select("line.zero0");
  if (zl.empty()) zl = svg.append("line").attr("class", "zero zero0");
  zl.attr("y1", mt - 4).attr("y2", H - mb + 4).transition(T(animate)).attr("x1", x(0)).attr("x2", x(0));

  const g = layer(svg, "rows").selectAll("g.row").data(rows, (d) => d.parliament);
  const ge = g.enter().append("g").attr("class", "row focusable").attr("tabindex", 0).attr("role", "button").style("cursor", "pointer");
  ge.append("rect").attr("class", "hit");
  ge.append("rect").attr("class", "within");
  ge.append("rect").attr("class", "comp");
  ge.append("line").attr("class", "total");
  ge.append("text").attr("class", "lab").attr("text-anchor", "end");
  ge.append("text").attr("class", "sub muted").attr("text-anchor", "end");
  ge.append("text").attr("class", "val");
  const gm = ge.merge(g).attr("transform", (d, i) => `translate(0,${mt + i * rowH})`);
  gm.attr("aria-label", (d) => decompSentence(d).replace(/<[^>]+>/g, "") + " Press Enter to filter the page on this parliament.")
    .on("click", (e, d) => setState({ parl: d.parliament }))
    .on("keydown", (e, d) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setState({ parl: d.parliament }); } });
  const bh = Math.max(12, rowH * 0.42);
  gm.select(".hit").attr("x", 0).attr("width", W).attr("height", rowH).attr("rx", 6)
    .attr("fill", (d) => (d.parliament === focus.parliament ? c.empty : "transparent"));
  // within from 0; composition stacked after it when same sign, else from 0 the other way
  const compStart = (d) => ((d.within >= 0) === (d.composition >= 0) ? d.within : 0);
  const seg = (a, b) => ({ x: x(Math.min(a, b)), w: Math.max(0, Math.abs(x(b) - x(a)) - 2) });
  gm.select(".within").attr("y", rowH / 2 - bh / 2).attr("height", bh).attr("rx", 3).attr("fill", c.hot)
    .transition(T(animate)).attr("x", (d) => seg(0, d.within).x + (d.within < 0 ? 2 : 0)).attr("width", (d) => seg(0, d.within).w);
  gm.select(".comp").attr("y", rowH / 2 - bh / 2).attr("height", bh).attr("rx", 3).attr("fill", c.comp)
    .transition(T(animate))
    .attr("x", (d) => seg(compStart(d), compStart(d) + d.composition).x + (d.composition >= 0 ? 2 : 0))
    .attr("width", (d) => Math.max(1, seg(compStart(d), compStart(d) + d.composition).w));
  gm.select(".total").attr("y1", rowH / 2 - bh / 2 - 5).attr("y2", rowH / 2 + bh / 2 + 5)
    .attr("stroke", c.ink).attr("stroke-width", 3).attr("stroke-linecap", "round")
    .transition(T(animate)).attr("x1", (d) => x(d.total_change)).attr("x2", (d) => x(d.total_change));
  gm.select(".lab").attr("x", ml - 10).attr("y", rowH / 2 - 2)
    .attr("font-weight", (d) => (d.parliament === "ALL" || d.parliament === focus.parliament ? 700 : 400)).text(lab);
  gm.select(".sub").attr("x", ml - 10).attr("y", rowH / 2 + fs).attr("font-size", fs * 0.78)
    .text((d) => `${d.period_start}–${d.period_end}`);
  gm.select(".val").attr("y", rowH / 2).attr("dy", "0.35em").attr("font-size", fs * 0.9).attr("font-weight", 600)
    .transition(T(animate))
    .attr("x", (d) => x(d3.max([0, d.total_change, d.within, compStart(d) + d.composition])) + 8)
    .text((d) => `Δ ${sgn(d.total_change)}`);
  g.exit().remove();
  withTip(gm, (d) => `<b>${parlLabel(d.parliament)}</b> · ${d.period_start}–${d.period_end}<br>Total change ${sgn(d.total_change, 3)} SD<br>Within-topic ${sgn(d.within, 3)} · Composition ${sgn(d.composition, 3)}` +
    (d.n_start ? `<br><span class="t-sub">${fmtInt(d.n_start)} → ${fmtInt(d.n_end)} speeches in the first / last ${d.window_years || ""} years</span>` : ""));
  setAlt("decomp-alt", rows.map((d) => decompSentence(d).replace(/<[^>]+>/g, "")).join(" "));
}

// =====================================================================================
// 5. INTERNATIONAL: tile map + small multiples
// =====================================================================================
const TILE_POS = { UK: [2, 0], US: [0, 1], FR_AN: [2, 1], DE: [3, 1], FR_SEN: [2, 2], IT: [3, 2] };
const TILE_CODE = { UK: "UK", US: "US", FR_AN: "FR", FR_SEN: "FR", DE: "DE", IT: "IT" };
const TILE_SUB = { UK: "Commons", US: "Congress", FR_AN: "Assembly", FR_SEN: "Senate", DE: "Bundestag", IT: "Parliament" };
export function renderCountries(ctx, animate) {
  const { R, state, parls, setState } = ctx;
  const el = $("tiles-chart");
  if (!has(R, "topic_slopes")) { notAvailable(el, "Tile map"); return renderMultiples(ctx, animate); }
  const theme = state.theme;
  $("countries-title").textContent = `${theme}: where does it heat up?`;
  const c = colors(), fs = fontPx();
  const W = widthOf(el);
  const per = (R.topic_slopes || []).filter((r) => r.parliament !== "ALL");
  const lim = Math.max(0.05, d3.max(per, (r) => Math.abs(r.slope_per_decade)));
  const color = divergingScale(lim);
  const codes = Object.keys(TILE_POS);
  parls.forEach((p) => { if (!codes.includes(p)) codes.push(p); });
  const pos = (p, i) => TILE_POS[p] || [i % 4, 3];
  const gap = 8;
  const tw = Math.min(isPitch() ? 210 : 140, (W - 3 * gap) / 4);
  const th = tw * 0.82;
  const tfs = Math.min(fs, tw / 8.5); // tile text scales with the tile on small screens
  const nRows = d3.max(codes, (p, i) => pos(p, i)[1]) + 1;
  const H = nRows * (th + gap) + fs * 1.6;
  const svg = svgIn(el, W, H, null);
  const ox = (W - (4 * tw + 3 * gap)) / 2;
  const sl = slopesFor(R, "ALL");
  const data = codes.map((p, i) => {
    const r = (R.topic_slopes || []).find((s) => s.parliament === p && s.topic === theme) || null;
    return { p, r, pos: pos(p, i), inData: parls.includes(p) };
  });
  const g = svg.selectAll("g.tile").data(data, (d) => d.p);
  const ge = g.enter().append("g").attr("class", "tile focusable");
  ge.append("rect").attr("class", "cell");
  ge.append("text").attr("class", "code").attr("text-anchor", "middle");
  ge.append("text").attr("class", "sub").attr("text-anchor", "middle");
  ge.append("text").attr("class", "val").attr("text-anchor", "middle");
  const gm = ge.merge(g)
    .attr("transform", (d) => `translate(${ox + d.pos[0] * (tw + gap)},${d.pos[1] * (th + gap)})`)
    .classed("selected", (d) => d.p === state.parl).classed("nodata", (d) => !d.r)
    .attr("tabindex", (d) => (d.r ? 0 : null)).attr("role", (d) => (d.r ? "button" : "img"))
    .attr("aria-label", (d) => (d.r ? `${parlLabel(d.p)}: ${theme} ${sgn(d.r.slope_per_decade)} SD per decade${isSig(d.r) ? "" : ", not significant"}. Press Enter to filter the page.` : `${parlLabel(d.p)}: not in the corpus`))
    .on("click", (e, d) => { if (d.r) setState({ parl: d.p === state.parl ? "ALL" : d.p }); })
    .on("keydown", (e, d) => { if (d.r && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); setState({ parl: d.p === state.parl ? "ALL" : d.p }); } });
  const fillOf = (d) => (d.r ? color(d.r.slope_per_decade) : c.empty);
  const inkOn = (d) => (d.r && d3.hcl(fillOf(d)).l < 58 ? "#ffffff" : "#191919");
  gm.select("rect").attr("width", tw).attr("height", th).attr("rx", 10)
    .attr("stroke-dasharray", (d) => (d.r ? null : "4 3")).attr("stroke", (d) => (d.r ? null : c.line))
    .transition(T(animate)).attr("fill", fillOf);
  gm.select(".code").attr("x", tw / 2).attr("y", th * 0.36).attr("font-size", tfs * 1.5).attr("font-weight", 800)
    .style("fill", (d) => (d.r ? inkOn(d) : c.ink2)).text((d) => TILE_CODE[d.p] || d.p);
  gm.select(".sub").attr("x", tw / 2).attr("y", th * 0.36 + tfs * 1.25).attr("font-size", tfs * 0.8)
    .style("fill", (d) => (d.r ? inkOn(d) : c.ink2)).text((d) => TILE_SUB[d.p] || "");
  gm.select(".val").attr("x", tw / 2).attr("y", th * 0.84).attr("font-size", tfs * 1.05).attr("font-weight", 700)
    .style("fill", (d) => (d.r ? inkOn(d) : c.ink2))
    .text((d) => (d.r ? sgn(d.r.slope_per_decade) + (isSig(d.r) ? "" : " n.s.") : d.inData ? "–" : tw < 110 ? "no data" : "not in corpus"));
  g.exit().remove();
  withTip(gm.filter((d) => !!d.r), (d) => `<b>${parlLabel(d.p)}</b><br>${theme}: ${sgn(d.r.slope_per_decade, 3)} SD per decade<br><span class="t-sub">95% CI ${sgn(d.r.ci_low, 3)} to ${sgn(d.r.ci_high, 3)} · ${fmtP(d.r.p_value)} · ${fmtInt(d.r.n)} speeches</span>`);
  let note = svg.select("text.note");
  if (note.empty()) note = svg.append("text").attr("class", "note muted");
  note.attr("x", ox).attr("y", H - 4).attr("font-size", fs * 0.78)
    .text(`Colour scale ±${lim.toFixed(2)} SD per decade · all parliaments: ${sl.get(theme) ? sgn(sl.get(theme).slope_per_decade) : "–"}`);
  const rated = data.filter((d) => d.r);
  setAlt("tiles-alt", `${theme}, within-topic trend per chamber: ` + rated.map((d) => `${parlLabel(d.p)} ${sgn(d.r.slope_per_decade)}${isSig(d.r) ? "" : " (not significant)"}`).join("; ") + ".");
  renderMultiples(ctx, animate);
}
function renderMultiples(ctx, animate) {
  const { R, state, topics, parls } = ctx;
  const el = $("multiples-chart");
  if (!has(R, "heatmap")) return notAvailable(el, "Small multiples");
  const theme = state.theme, resid = state.mode === "resid", key = resid ? "beyond" : "raw";
  const c = colors(), fs = fontPx();
  const W = widthOf(el);
  const cols = W < 420 ? 1 : 2;
  const gap = 18, pw = (W - (cols - 1) * gap) / cols;
  const ph = isPitch() ? Math.min(220, (window.innerHeight * 0.62) / Math.ceil(parls.length / cols) - 20) : 120;
  const series = parls.map((p) => ({ p, s: themeSeries(R, theme, p, topics) }));
  const nr = Math.ceil(series.length / cols);
  const H = nr * (ph + gap + fs * 1.4);
  const svg = svgIn(el, W, H, `${theme}: yearly emotionality (${resid ? "beyond the topic" : "raw"}) in each chamber`);
  const years = (R.meta && R.meta.years) || d3.extent(R.heatmap, (r) => r.year);
  const all = series.flatMap((d) => d.s.map((v) => v[key])).filter((v) => v !== null);
  const ext = Math.max(0.2, d3.max(all.map(Math.abs)) || 0.5);
  const x = d3.scaleLinear().domain(years).range([fs * 2.6, pw - 6]);
  const y = d3.scaleLinear().domain([-ext, ext]).nice().range([ph, fs * 0.9]);
  const g = svg.selectAll("g.mini").data(series, (d) => d.p);
  const ge = g.enter().append("g").attr("class", "mini");
  ge.append("rect").attr("class", "frame");
  ge.append("text").attr("class", "ttl");
  ge.append("g").attr("class", "yax axis");
  ge.append("line").attr("class", "zero");
  ge.append("path").attr("class", "ln");
  ge.append("g").attr("class", "pts");
  ge.append("text").attr("class", "yr0 muted");
  ge.append("text").attr("class", "yr1 muted").attr("text-anchor", "end");
  const gm = ge.merge(g).attr("transform", (d, i) => `translate(${(i % cols) * (pw + gap)},${Math.floor(i / cols) * (ph + gap + fs * 1.4) + fs * 1.2})`);
  gm.select(".frame").attr("x", -6).attr("y", -fs * 1.2 - 4).attr("width", pw + 10).attr("height", ph + fs * 1.4 + 18).attr("rx", 8)
    .attr("fill", "none").attr("stroke", (d) => (d.p === state.parl ? c.ink : "none")).attr("stroke-width", 1.5);
  const sl = new Map((R.topic_slopes || []).filter((r) => r.topic === theme).map((r) => [r.parliament, r]));
  gm.select(".ttl").attr("y", -4).attr("font-size", fs * 0.9).attr("font-weight", 600)
    .text((d) => `${parlShort(d.p)}${sl.get(d.p) ? ` · ${sgn(sl.get(d.p).slope_per_decade)}/decade${isSig(sl.get(d.p)) ? "" : " n.s."}` : ""}`);
  gm.select(".yax").attr("transform", `translate(${fs * 2.6},0)`).each(function () {
    d3.select(this).call(d3.axisLeft(y).ticks(3).tickFormat((v) => sgn(v, 1)).tickSize(2)).call((s) => s.select(".domain").remove())
      .selectAll("text").attr("font-size", fs * 0.78);
  });
  gm.select(".zero").attr("x1", x.range()[0]).attr("x2", x.range()[1]).attr("y1", y(0)).attr("y2", y(0));
  const line = d3.line().defined((v) => v[key] !== null).x((v) => x(v.year)).y((v) => y(v[key])).curve(d3.curveMonotoneX);
  gm.select(".ln").attr("fill", "none").attr("stroke", resid ? c.hot : c.ink2).attr("stroke-width", 2)
    .transition(T(animate)).attr("d", (d) => (d.s.length ? line(d.s) : null));
  gm.select(".yr0").attr("x", x.range()[0]).attr("y", ph + fs * 1.1).attr("font-size", fs * 0.78).text(years[0]);
  gm.select(".yr1").attr("x", x.range()[1]).attr("y", ph + fs * 1.1).attr("font-size", fs * 0.78).text(years[1]);
  gm.each(function (d) {
    const pts = d3.select(this).select(".pts").selectAll("circle").data(d.s.filter((v) => v[key] !== null), (v) => v.year);
    const pm = pts.enter().append("circle").attr("r", 3).merge(pts)
      .attr("fill", resid ? c.hot : c.ink2).attr("stroke", c.surface).attr("stroke-width", 1);
    pm.transition(T(animate)).attr("cx", (v) => x(v.year)).attr("cy", (v) => y(v[key]));
    pts.exit().remove();
    withTip(pm, (v) => `<b>${parlShort(d.p)}</b> · ${v.year}<br>${resid ? "Beyond the topic" : "Raw"}: ${sgn(v[key])} SD<br><span class="t-sub">${fmtInt(v.n)} speeches</span>`);
  });
  g.exit().remove();
  setAlt("multiples-alt", `${theme}, yearly ${resid ? "beyond-the-topic" : "raw"} emotionality per chamber: ` +
    series.map((d) => d.s.length ? `${parlShort(d.p)} from ${sgn(d.s[0][key])} (${d.s[0].year}) to ${sgn(d.s[d.s.length - 1][key])} (${d.s[d.s.length - 1].year})` : `${parlShort(d.p)} no cell with ${MIN_CELL}+ speeches`).join("; ") + ".");
}

// =====================================================================================
// 6. THEME EXPLORER
// =====================================================================================
export function renderExplorer(ctx, animate) {
  const { R, state, topics, parls } = ctx;
  const theme = state.theme;
  const c = colors(), fs = fontPx();
  $("explorer-title").textContent = `Explore a theme: ${theme}`;
  // (a) slope per parliament
  const el = $("explorer-slopes");
  if (!has(R, "topic_slopes")) notAvailable(el, "Slopes per parliament");
  else {
    const rows = ["ALL", ...parls].map((p) => (R.topic_slopes || []).find((r) => r.topic === theme && r.parliament === p)).filter(Boolean);
    const W = widthOf(el);
    const ml = d3.max(rows, (r) => (r.parliament === "ALL" ? "All parliaments" : parlShort(r.parliament)).length) * charW() + 14;
    const mr = fs * 3.4, rowH = Math.max(28, fs * 2.3), mb = fs * 2.2;
    const H = rows.length * rowH + mb;
    const svg = svgIn(el, W, H, null);
    const x = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (r) => r.ci_low)), Math.max(0, d3.max(rows, (r) => r.ci_high))]).nice().range([ml, W - mr]);
    const ax = layer(svg, "axis").attr("transform", `translate(0,${H - mb + 4})`);
    ax.transition(T(animate)).call(d3.axisBottom(x).ticks(4).tickFormat((v) => sgn(v)).tickSizeOuter(0));
    ax.selectAll("text").attr("font-size", fs * 0.8);
    let z = svg.select("line.zero");
    if (z.empty()) z = svg.append("line").attr("class", "zero");
    z.attr("y1", 0).attr("y2", H - mb + 4).transition(T(animate)).attr("x1", x(0)).attr("x2", x(0));
    const g = layer(svg, "rows").selectAll("g.row").data(rows, (r) => r.parliament);
    const ge = g.enter().append("g").attr("class", "row");
    ge.append("line").attr("class", "ci"); ge.append("circle").attr("class", "dot");
    ge.append("text").attr("class", "lab").attr("text-anchor", "end").attr("dy", "0.35em");
    ge.append("text").attr("class", "val").attr("dy", "0.35em");
    const gm = ge.merge(g).attr("transform", (r, i) => `translate(0,${i * rowH + rowH / 2})`);
    gm.select(".ci").attr("stroke", c.ink2).attr("stroke-width", 2).attr("stroke-linecap", "round")
      .transition(T(animate)).attr("x1", (r) => x(r.ci_low)).attr("x2", (r) => x(r.ci_high));
    gm.select(".dot").attr("r", 6).attr("stroke", c.surface).attr("stroke-width", 2)
      .transition(T(animate)).attr("cx", (r) => x(r.slope_per_decade)).attr("fill", (r) => slopeColor(r, c));
    gm.select(".lab").attr("x", ml - 10).attr("font-weight", (r) => (r.parliament === state.parl ? 700 : 400))
      .text((r) => (r.parliament === "ALL" ? "All parliaments" : parlShort(r.parliament)));
    gm.select(".val").attr("font-size", fs * 0.85).transition(T(animate)).attr("x", (r) => x(r.ci_high) + 6)
      .text((r) => sgn(r.slope_per_decade) + (isSig(r) ? "" : " n.s."));
    g.exit().remove();
    withTip(gm, (r) => `<b>${parlLabel(r.parliament)}</b><br>${sgn(r.slope_per_decade, 3)} SD per decade<br><span class="t-sub">95% CI ${sgn(r.ci_low, 3)} to ${sgn(r.ci_high, 3)} · ${fmtP(r.p_value)} · ${fmtInt(r.n)} speeches</span>`);
    setAlt("explorer-alt", `${theme}: ` + rows.map((r) => `${parlLabel(r.parliament)} ${sgn(r.slope_per_decade)}${isSig(r) ? "" : " (not significant)"}`).join("; ") + " SD per decade.");
  }
  // (b) raw vs beyond time series
  const es = $("explorer-series");
  $("explorer-series-title").textContent = `Raw vs beyond the topic, ${parlShort(state.parl) === "All" ? "all parliaments" : parlShort(state.parl)}`;
  if (!has(R, "heatmap")) notAvailable(es, "Time series");
  else {
    const s = themeSeries(R, theme, state.parl, topics);
    if (!s.length) { es.innerHTML = `<p class="na">No year with ${MIN_CELL}+ speeches on this theme here.</p>`; }
    else {
      const W = widthOf(es), H = isPitch() ? 360 : 230, ml = fs * 3, mr = fs * 6.5, mt = 10, mb = fs * 2.2;
      const svg = svgIn(es, W, H, `${theme}: raw and beyond-the-topic emotionality by year`);
      const x = d3.scaleLinear().domain(d3.extent(s, (v) => v.year)).range([ml, W - mr]);
      const vals = s.flatMap((v) => [v.raw, v.beyond]).filter((v) => v !== null);
      const y = d3.scaleLinear().domain(d3.extent([0, ...vals])).nice().range([H - mb, mt]);
      const ax = layer(svg, "axis").attr("transform", `translate(0,${H - mb})`);
      ax.call(d3.axisBottom(x).ticks(Math.min(6, s.length)).tickFormat(d3.format("d")).tickSizeOuter(0));
      const ay = layer(svg, "yaxis axis").attr("transform", `translate(${ml},0)`);
      ay.transition(T(animate)).call(d3.axisLeft(y).ticks(4).tickFormat((v) => sgn(v, 1)).tickSize(-(W - ml - mr)));
      ay.selectAll(".tick line").attr("class", "gridline"); ay.select(".domain").remove();
      svg.selectAll(".axis text").attr("font-size", fs * 0.8);
      const series = [{ k: "raw", name: "Raw", col: c.ink2 }, { k: "beyond", name: "Beyond the topic", col: c.hot }];
      const line = (k) => d3.line().defined((v) => v[k] !== null).x((v) => x(v.year)).y((v) => y(v[k])).curve(d3.curveMonotoneX);
      const ls = layer(svg, "lines").selectAll("g.ser").data(series, (d) => d.k);
      const le = ls.enter().append("g").attr("class", "ser"); le.append("path"); le.append("text").attr("class", "end").attr("dy", "0.35em");
      const lm = le.merge(ls);
      lm.select("path").attr("fill", "none").attr("stroke", (d) => d.col).attr("stroke-width", 2)
        .attr("stroke-dasharray", (d) => (d.k === "raw" ? "5 3" : null))
        .transition(T(animate)).attr("d", (d) => line(d.k)(s));
      const last = s[s.length - 1];
      lm.select(".end").attr("font-size", fs * 0.82).attr("font-weight", 600).attr("x", x(last.year) + 6)
        .transition(T(animate)).attr("y", (d, i) => y(last[d.k] ?? 0) + (i ? 7 : -7)).text((d) => d.name);
      // crosshair + tooltip
      let rule = svg.select("line.rule");
      if (rule.empty()) rule = svg.append("line").attr("class", "rule").attr("stroke", c.ink2).attr("stroke-width", 1).attr("opacity", 0);
      let ov = svg.select("rect.overlay");
      if (ov.empty()) ov = svg.append("rect").attr("class", "overlay").attr("fill", "transparent");
      ov.attr("x", ml).attr("y", mt).attr("width", Math.max(0, W - ml - mr)).attr("height", H - mt - mb)
        .on("pointermove", (e) => {
          const [px] = d3.pointer(e); const yr = x.invert(px);
          const v = s.reduce((a, b) => (Math.abs(b.year - yr) < Math.abs(a.year - yr) ? b : a));
          rule.attr("x1", x(v.year)).attr("x2", x(v.year)).attr("y1", mt).attr("y2", H - mb).attr("opacity", 0.6);
          showTip(e, `<b>${theme}</b> · ${v.year}<br>Beyond the topic: ${sgn(v.beyond)} SD<br>Raw: ${sgn(v.raw)} SD<br><span class="t-sub">${fmtInt(v.n)} speeches</span>`);
        })
        .on("pointerleave", () => { rule.attr("opacity", 0); hideTip(); });
    }
  }
  // (c) vocabulary
  renderTerms(R, theme, state.parl);
}
function renderTerms(R, theme, parl) {
  const box = $("explorer-terms");
  const esc = (s) => String(s).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
  if (has(R, "topic_terms")) {
    let rows = R.topic_terms.filter((r) => r.topic === theme && r.parliament === parl);
    if (!rows.length) rows = R.topic_terms.filter((r) => r.topic === theme && r.parliament === "ALL");
    if (rows.length) {
      box.innerHTML = `<p class="howto small">Most characteristic words of the theme per period (TF-IDF, aggregated; no names).</p>` +
        rows.map((r) => `<div class="term-box"><h4>${esc(r.period)}${r.parliament !== "ALL" ? " · " + esc(parlShort(r.parliament)) : ""}</h4><ul>${r.terms.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`).join("");
      return;
    }
  }
  if (has(R, "topic_seed_terms")) {
    const LANG = { en: "English", fr: "French", it: "Italian", de: "German" };
    const rows = R.topic_seed_terms.filter((r) => r.topic === theme);
    if (rows.length) {
      box.innerHTML = `<p class="howto small" style="grid-column:1/-1">Highest-weight terms of the hand-written theme dictionary that bootstraps our classifier (official Hi!ckathon theme list plus country-specific additions). Per-period vocabulary learned from the speeches is not published yet.</p>` +
        rows.map((r) => `<div class="term-box"><h4>${esc(LANG[r.language] || r.language)}</h4><ul>${r.terms.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></div>`).join("");
      return;
    }
  }
  box.innerHTML = `<p class="na">Theme vocabulary is not published: the seed dictionary is organiser material.</p>`;
}

// =====================================================================================
// 7. ROBUSTNESS forest plot
// =====================================================================================
export function renderRobust(ctx, animate) {
  const { R, state } = ctx;
  const el = $("robust-chart");
  const theme = state.theme;
  if (!has(R, "robustness")) return notAvailable(el, "Robustness checks");
  const main = (R.topic_slopes || []).find((r) => r.topic === theme && r.parliament === "ALL");
  const checks = robustFor(R, theme);
  if (!checks.length) return notAvailable(el, `Robustness for ${theme}`);
  const rows = [...(main ? [{ ...main, check: "main", label: "Main estimate (all parliaments)", group: "Main" }] : []),
    ...checks.map((r) => ({ ...r, label: checkLabel(r.check), group: checkGroup(r.check) }))];
  const comparable = checks.filter((r) => r.check !== "relative_parl_year_fe" && !r.check.startsWith("placebo"));
  const same = main ? comparable.filter((r) => Math.sign(r.slope_per_decade) === Math.sign(main.slope_per_decade)).length : 0;
  const plac = checks.find((r) => r.check.startsWith("placebo"));
  $("robust-title").textContent = main
    ? `${theme}: ${same} of ${comparable.length} alternative estimates keep the sign${plac ? `; the placebo collapses to ${sgn(plac.slope_per_decade)}` : ""}`
    : `Robustness checks: ${theme}`;
  const c = colors(), fs = fontPx();
  const W = widthOf(el), narrow = narrowAt(W);
  const ml = Math.min(W * 0.55, d3.max(rows, (r) => r.label.length) * charW() * (narrow ? 0.9 : 1) + 14);
  const mr = fs * 3.6, rowH = isPitch() ? 40 : Math.max(26, fs * 2.1), mb = fs * 2.4, mt = 4;
  const H = mt + rows.length * rowH + mb;
  const svg = svgIn(el, W, H, null);
  const lo = Math.min(0, d3.min(rows, (r) => r.ci_low)), hi = Math.max(0, d3.max(rows, (r) => r.ci_high));
  const x = d3.scaleLinear().domain([lo, hi]).nice().range([ml, W - mr]);
  const ax = layer(svg, "axis").attr("transform", `translate(0,${H - mb + 4})`);
  ax.transition(T(animate)).call(d3.axisBottom(x).ticks(narrow ? 4 : 6).tickFormat((v) => sgn(v)).tickSizeOuter(0));
  ax.selectAll("text").attr("font-size", fs * 0.82);
  let xl = svg.select("text.xlabel");
  if (xl.empty()) xl = svg.append("text").attr("class", "xlabel muted").attr("text-anchor", "end");
  xl.attr("x", W - mr).attr("y", H - 2).attr("font-size", fs * 0.78).text("SD per decade");
  let z = svg.select("line.zero");
  if (z.empty()) z = svg.append("line").attr("class", "zero");
  z.attr("y1", mt).attr("y2", H - mb + 4).transition(T(animate)).attr("x1", x(0)).attr("x2", x(0));
  let ml2 = svg.select("line.mainref");
  if (ml2.empty()) ml2 = svg.append("line").attr("class", "mainref").attr("stroke-dasharray", "4 4");
  ml2.attr("stroke", c.hot).attr("stroke-width", 1.5).attr("y1", mt).attr("y2", H - mb + 4).attr("opacity", main ? 1 : 0)
    .transition(T(animate)).attr("x1", main ? x(main.slope_per_decade) : 0).attr("x2", main ? x(main.slope_per_decade) : 0);
  const g = layer(svg, "rows").selectAll("g.row").data(rows, (r) => r.check);
  const ge = g.enter().append("g").attr("class", "row");
  ge.append("rect").attr("class", "band");
  ge.append("line").attr("class", "ci"); ge.append("circle").attr("class", "dot");
  ge.append("text").attr("class", "lab").attr("text-anchor", "end").attr("dy", "0.35em");
  ge.append("text").attr("class", "val").attr("dy", "0.35em");
  const gm = ge.merge(g).attr("transform", (r, i) => `translate(0,${mt + i * rowH + rowH / 2})`);
  gm.select(".band").attr("x", 0).attr("width", W).attr("y", -rowH / 2).attr("height", rowH)
    .attr("fill", (r, i) => (r.check === "main" ? c.empty : r.group === "Placebo" ? c.empty : "transparent"));
  gm.select(".ci").attr("stroke", c.ink2).attr("stroke-width", 2).attr("stroke-linecap", "round")
    .transition(T(animate)).attr("x1", (r) => x(r.ci_low)).attr("x2", (r) => x(r.ci_high));
  gm.select(".dot").attr("r", (r) => (r.check === "main" ? 7 : 5.5)).attr("stroke", c.surface).attr("stroke-width", 2)
    .transition(T(animate)).attr("cx", (r) => x(r.slope_per_decade))
    .attr("fill", (r) => (r.group === "Placebo" ? c.ink2 : slopeColor(r, c)));
  gm.select(".lab").attr("x", ml - 10).attr("font-size", fs * (narrow ? 0.8 : 0.9))
    .attr("font-weight", (r) => (r.check === "main" || r.group === "Placebo" ? 700 : 400)).text((r) => r.label);
  gm.select(".val").attr("font-size", fs * 0.82).transition(T(animate)).attr("x", (r) => x(r.ci_high) + 6)
    .text((r) => sgn(r.slope_per_decade));
  g.exit().remove();
  withTip(gm, (r) => `<b>${r.label}</b><br>${sgn(r.slope_per_decade, 3)} SD per decade<br><span class="t-sub">95% CI ${sgn(r.ci_low, 3)} to ${sgn(r.ci_high, 3)}${r.p_value !== undefined ? " · " + fmtP(r.p_value) : ""}${r.check === "relative_parl_year_fe" ? "<br>Measured relative to the average theme" : ""}</span>`);
  setAlt("robust-alt", `Robustness for ${theme}: ` + rows.map((r) => `${r.label} ${sgn(r.slope_per_decade)} (95% CI ${sgn(r.ci_low)} to ${sgn(r.ci_high)})`).join("; ") + ".");
}

// =====================================================================================
// 8. METHOD cards, FAIRNESS table, USE CASE
// =====================================================================================
export function renderMethod(ctx) {
  const { R, parls } = ctx;
  const m = R.meta || {};
  const fair = R.fairness || [];
  const f = (p, metric) => { const r = fair.find((x) => x.parliament === p && x.metric === metric); return r ? r.value : null; };
  const f1 = fair.filter((x) => x.metric === "topic_macro_f1");
  const f1All = f1.find((x) => x.parliament === "ALL");
  const audit = fair.find((x) => x.metric === "topic_audit_precision");
  const cards = [
    ["Emotionality index E", m.E_definition || "Not available yet."],
    ["Themes, no pre-trained model", `A hand-written seed dictionary gives weak labels to unambiguous speeches; a TF-IDF + logistic-regression classifier trained on them labels the rest into the ${(m.topics || []).length || 10} themes.` +
      (f1All ? ` Macro-F1 vs held-out seed labels: ${f1All.value.toFixed(2)}.` : "") + (audit ? ` Manual audit: ${fmtPct(audit.value)} correctly themed.` : "")],
    ["Fixed effects: what each absorbs", "Theme × parliament effects absorb everything the topic alone explains (its usual level in each chamber). Speech-form controls (length, lexicon coverage, word and sentence length, lexical diversity, numbers) absorb changes in style. A stricter variant adds parliament × year effects for every common shock. Errors clustered by parliament × year."],
    ["Composition vs within", "The change in mean E between the first and last five years of each chamber is split exactly (symmetric shift-share) into more time on hot themes (composition) and the same themes getting hotter (within)."],
    ["Frugal by design", `${m.runtime_seconds_10k !== undefined ? m.runtime_seconds_10k.toFixed(0) + " s" : "–"} end to end on 10,000 speeches, laptop CPU only. No GPU, no pre-trained model, no external data. Main estimates on ${fmtInt(m.n_speeches)} speeches.`],
  ];
  $("method-cards").innerHTML = cards.map((cd, i) => `<article class="card"><div class="num">0${i + 1}</div><h3>${cd[0]}</h3><p>${cd[1]}</p></article>`).join("");

  const tbl = $("fairness-table");
  if (!fair.length) tbl.innerHTML = `<p class="na">Fairness metrics: not available yet.</p>`;
  else {
    const cols = [["share_kept_after_cleaning", "Kept after cleaning", "pct"], ["lexicon_coverage_mean", "Lexicon coverage", "pct"],
      ["arousal_raw_mean", "Raw arousal, mean", "num"], ["arousal_raw_sd", "Raw arousal, SD", "num"],
      ["share_topic_assigned", "Assigned to a theme", "pct"], ["topic_macro_f1", "Theme macro-F1", "num"]];
    const fmtV = (v, k) => (v === null ? "–" : k === "pct" ? fmtPct(v) : v.toFixed(3));
    const rowsP = [...parls, ...(f1All ? ["ALL"] : [])];
    const lang = (p) => { const r = fair.find((x) => x.parliament === p && x.language); return r ? r.language.toUpperCase() : "–"; };
    tbl.innerHTML = `<table><caption class="sr-only">Measurement and classification quality per parliament</caption><thead><tr><th scope="col">Parliament</th><th scope="col">Language</th>${cols.map((c) => `<th scope="col">${c[1]}</th>`).join("")}</tr></thead><tbody>` +
      rowsP.map((p) => `<tr><th scope="row">${parlLabel(p)}</th><td>${p === "ALL" ? "all" : lang(p)}</td>${cols.map((c) => `<td>${fmtV(f(p, c[0]), c[2])}</td>`).join("")}</tr>`).join("") + "</tbody></table>";
  }
  const lowF1 = f1.filter((x) => x.parliament !== "ALL").sort((a, b) => a.value - b.value)[0];
  const lim = [
    "No speaker identifier is available in the corpus, so speaker effects cannot be absorbed; trends could partly reflect who speaks.",
    "Emotion is read from a word lexicon (arousal), which misses irony, tone of voice and context.",
    "Themes are predicted, not hand-coded" + (lowF1 ? `; recognition is weakest in ${parlLabel(lowF1.parliament)} (macro-F1 ${lowF1.value.toFixed(2)}).` : "."),
    "Chambers cover different years, so pooled yearly cells mix whichever chambers sit that year; slopes are always estimated within chamber.",
  ];
  const expected = ["FR_AN", "FR_SEN", "US", "UK", "IT", "DE"].filter((p) => !parls.includes(p));
  if (expected.length) lim.push(`No speeches from ${expected.map(parlLabel).join(", ")} are in the corpus.`);
  $("limits").innerHTML = lim.map((l) => `<li>${l}</li>`).join("");

  const h1 = (R.headlines || [])[0], h3 = headline(R, "h3");
  $("usecase-take").textContent = [h1 && h1.text, h3 && h3.text].filter(Boolean).join(" ");
  $("usecase-frugal").textContent = m.runtime_seconds_10k !== undefined
    ? `the whole analysis runs in ${m.runtime_seconds_10k.toFixed(0)} s on 10,000 speeches on a laptop CPU, with no GPU and no pre-trained model.`
    : "laptop CPU only, no pre-trained model.";
  $("footer-meta").textContent = `Results generated ${m.generated_at ? m.generated_at.slice(0, 10) : "–"}${m.site && m.site.synced_at ? ` · synced ${m.site.synced_at.slice(0, 10)}` : ""}${m.mock ? " · MOCK DATA" : ""}`;
}
