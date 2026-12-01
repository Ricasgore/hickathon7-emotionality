# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Write `results/results.json` (aggregates only, no row-level data) and paper figures."""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from . import config as C  # noqa: E402
from .emotion import E_DEFINITION  # noqa: E402

# Okabe-Ito colour-blind-safe palette, one colour per parliament.
PARL_COLORS = {"FR_AN": "#0072B2", "FR_SEN": "#56B4E9", "UK": "#D55E00",
               "US": "#CC79A7", "IT": "#009E73", "DE": "#E69F00", "ALL": "#000000"}
PARL_MARKERS = {"FR_AN": "o", "FR_SEN": "s", "UK": "^", "US": "D", "IT": "v", "DE": "P"}
MIN_CELL = 5   # heatmap cells with fewer speeches are not reported


def _clean(obj):
    """Recursively convert numpy types / NaN so the JSON is valid and portable."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        x = float(obj)
        return None if math.isnan(x) or math.isinf(x) else round(x, 6)
    return obj


def heatmap_table(df: pd.DataFrame) -> pd.DataFrame:
    """Mean raw and residualised E per topic x parliament x year (cells >= MIN_CELL)."""
    d = df[df["topic"].notna()]
    g = d.groupby(["topic", "parliament", "year"]).agg(
        e_raw_mean=("E", "mean"), e_resid_mean=("E_resid", "mean"), n=("E", "size"))
    return g[g["n"] >= MIN_CELL].reset_index()


def headlines(slopes: pd.DataFrame, dec: pd.DataFrame, rob: pd.DataFrame) -> list[dict]:
    """Candidate one-sentence headlines, each carrying one number (all data-driven)."""
    pooled = slopes[slopes["parliament"] == "ALL"].sort_values(
        "slope_per_decade", ascending=False)
    sig = pooled[(pooled["p_value"] < 0.05) & (pooled["slope_per_decade"] > 0)]
    top = pooled.iloc[0]
    out = [{"id": "h1",
            "text": (f"{len(sig)} of {len(pooled)} themes become significantly more "
                     "emotional over time, beyond their usual level"
                     + (f" (from {sig['slope_per_decade'].min():+.2f} to "
                        f"{sig['slope_per_decade'].max():+.2f} SD per decade)."
                        if len(sig) else ".")),
            "value": float(len(sig)), "unit": "themes"},
           {"id": "h2",
            "text": (f"{top.topic} is the theme where emotionality rises fastest: "
                     f"{top.slope_per_decade:+.2f} SD per decade."),
            "value": float(top.slope_per_decade), "unit": "SD per decade"}]
    rel = rob[rob["check"] == "relative_parl_year_fe"] if len(rob) else rob
    faster = rel[(rel["p_value"] < 0.05) & (rel["slope_per_decade"] > 0)] if len(rel) else rel
    if len(faster):
        f = faster.sort_values("slope_per_decade", ascending=False).iloc[0]
        out.append({"id": "h4",
                    "text": (f"Net of every parliament-year shock, {f.topic} heats up faster "
                             f"than the average theme: {f.slope_per_decade:+.2f} SD per "
                             "decade more."),
                    "value": float(f.slope_per_decade), "unit": "SD per decade"})
    allrow = dec[dec["parliament"] == "ALL"]
    if len(allrow) and abs(allrow["total_change"].iloc[0]) > 1e-9:
        share = 100 * allrow["within"].iloc[0] / allrow["total_change"].iloc[0]
        out.append({"id": "h3",
                    "text": (f"{share:.0f}% of the change in parliamentary emotionality "
                             "comes from the same topics becoming hotter, not from "
                             "more time spent on hot topics."),
                    "value": float(share), "unit": "% of total change"})
    return out


def build_results(df: pd.DataFrame, slopes: pd.DataFrame, dec: pd.DataFrame,
                  rob: pd.DataFrame, fair: pd.DataFrame, meta_extra: dict) -> dict:
    parls = [p for p in C.PARLIAMENT_ORDER if p in set(df["parliament"])]
    meta = {
        "mock": False,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_speeches": int(len(df)),
        "parliaments": parls,
        "years": [int(df["year"].min()), int(df["year"].max())],
        "E_definition": E_DEFINITION,
        "runtime_seconds_10k": read_runtime_10k(),
        "topics": C.TOPICS,
        **meta_extra,
    }
    slope_cols = ["topic", "parliament", "slope_per_decade", "ci_low", "ci_high",
                  "p_value", "n"]
    dec_cols = ["parliament", "period_start", "period_end", "total_change",
                "composition", "within", "window_years", "n_start", "n_end"]
    return _clean({
        "meta": meta,
        "topic_slopes": slopes[slope_cols].to_dict("records"),
        "heatmap": heatmap_table(df).to_dict("records"),
        "decomposition": dec[dec_cols].to_dict("records") if len(dec) else [],
        "robustness": rob.to_dict("records"),
        "fairness": fair.to_dict("records"),
        "headlines": headlines(slopes, dec, rob),
    })


def write_runtime_10k(seconds: float, breakdown: dict) -> None:
    """Record the timing of the reference 10,000-row run (read by the main run)."""
    C.RUNTIME_10K_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(C.RUNTIME_10K_PATH, "w", encoding="utf-8") as f:
        json.dump({"runtime_seconds_10k": seconds, "breakdown": breakdown,
                   "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                  f, indent=1)


def read_runtime_10k() -> float | None:
    if not C.RUNTIME_10K_PATH.exists():
        return None
    with open(C.RUNTIME_10K_PATH, encoding="utf-8") as f:
        return float(json.load(f)["runtime_seconds_10k"])


def figures_from_file(path: Path = C.RESULTS_PATH, fig_dir: Path = C.FIG_DIR) -> None:
    """Regenerate the figures from a saved results.json (no data needed)."""
    with open(path, encoding="utf-8") as f:
        make_figures(json.load(f), fig_dir)


def write_results(results: dict, path: Path = C.RESULTS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)


# --------------------------------------------------------------------------- figures
def _style() -> None:
    plt.rcParams.update({"font.size": 7, "axes.titlesize": 7.5, "axes.labelsize": 7,
                         "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
                         "legend.fontsize": 6, "axes.spines.top": False,
                         "axes.spines.right": False, "pdf.fonttype": 42})


def _save(fig, name: str, fig_dir: Path) -> None:
    fig_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(fig_dir / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_slopes(slopes: pd.DataFrame, fig_dir: Path = C.FIG_DIR) -> None:
    """Coefficient plot: pooled slope + 95% CI per topic, per-parliament markers."""
    _style()
    pooled = slopes[slopes["parliament"] == "ALL"].sort_values("slope_per_decade")
    order = list(pooled["topic"])
    ypos = {t: i for i, t in enumerate(order)}
    fig, ax = plt.subplots(figsize=(3.4, 2.9))
    ax.axvline(0, color="0.6", lw=0.6)
    parls = [p for p in C.PARLIAMENT_ORDER if p in set(slopes["parliament"])]
    for j, p in enumerate(parls):
        s = slopes[(slopes["parliament"] == p) & slopes["topic"].isin(order)]
        off = (j - (len(parls) - 1) / 2) * 0.11
        ax.scatter(s["slope_per_decade"], [ypos[t] + off for t in s["topic"]],
                   s=9, marker=PARL_MARKERS.get(p, "o"), color=PARL_COLORS.get(p),
                   alpha=0.85, lw=0, label=p, zorder=2)
    ax.errorbar(pooled["slope_per_decade"], range(len(order)),
                xerr=[pooled["slope_per_decade"] - pooled["ci_low"],
                      pooled["ci_high"] - pooled["slope_per_decade"]],
                fmt="o", color="black", ms=3.5, lw=1.2, capsize=0, zorder=3,
                label="Pooled, 95% CI")
    ax.set_yticks(range(len(order)), order)
    ax.set_ylim(-0.6, len(order) - 0.4)
    ax.set_xlabel("Within-topic change in emotionality E (SD per decade)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.35, -0.16), frameon=False, ncol=6,
              handletextpad=0.1, columnspacing=0.5, fontsize=5.5)
    _save(fig, "fig_slopes", fig_dir)


def fig_decomp(dec: pd.DataFrame, fig_dir: Path = C.FIG_DIR) -> None:
    """Stacked bars: composition vs within-topic part of the change in mean E."""
    _style()
    d = dec.copy()
    fig, ax = plt.subplots(figsize=(3.4, 1.9))
    x = np.arange(len(d))
    comp, within = d["composition"].values, d["within"].values
    # stack the within part on top of composition when both have the same sign
    base_w = np.where(np.sign(within) == np.sign(comp), comp, 0.0)
    ax.bar(x, comp, 0.6, color="#E69F00", label="Composition (topic mix)")
    ax.bar(x, within, 0.6, bottom=base_w, color="#0072B2", label="Within-topic")
    ax.scatter(x, d["total_change"], color="black", s=10, zorder=3, label="Total change")
    ax.axhline(0, color="0.4", lw=0.6)
    labels = [f"{p}\n'{str(a)[2:]}–'{str(b)[2:]}" if p != "ALL" else "Average"
              for p, a, b in zip(d["parliament"], d["period_start"], d["period_end"])]
    ax.set_xticks(x, labels, fontsize=5.5)
    ax.set_ylabel("Change in mean E (SD)")
    ax.legend(frameon=False, loc="upper left", ncol=3, bbox_to_anchor=(0, 1.15))
    _save(fig, "fig_decomp", fig_dir)


def fig_heatmap(heat: pd.DataFrame, fig_dir: Path = C.FIG_DIR) -> None:
    """Topic x 5-year period residual E (net of parliament x year and controls), pooled
    over parliaments and centred on each topic's own mean (from the heatmap table)."""
    _style()
    d = heat.copy()
    d["period"] = (d["year"] // 5) * 5
    d["w"] = d["e_resid_mean"] * d["n"]
    g = d.groupby(["topic", "period"])[["w", "n"]].sum()
    # edge periods hold few speeches (e.g. 1988-89: UK only); laxer threshold for small runs
    g = g[g["n"] >= (100 if d["n"].sum() >= 50_000 else 15)]
    if g.empty:
        return
    t = (g["w"] / g["n"]).unstack("period")
    t = t.reindex([x for x in C.TOPICS if x in t.index])
    # remove each topic's own average level: the map shows change *within* each topic
    t = t.sub(t.mean(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(3.4, 2.4))
    lim = np.nanmax(np.abs(t.values)) if np.isfinite(t.values).any() else 1
    im = ax.imshow(t.values, aspect="auto", cmap="RdBu_r", vmin=-lim, vmax=lim)
    ax.set_yticks(range(len(t.index)), t.index)
    ax.set_xticks(range(len(t.columns)), [f"{c}–{str(c + 4)[2:]}" for c in t.columns],
                  rotation=45, ha="right")
    fig.colorbar(im, ax=ax, label="E vs. topic average (SD)", shrink=0.8)
    _save(fig, "fig_heatmap", fig_dir)


def make_figures(results: dict, fig_dir: Path = C.FIG_DIR) -> None:
    """All paper figures, built from the results dict only (aggregates)."""
    fig_slopes(pd.DataFrame(results["topic_slopes"]), fig_dir)
    if results["decomposition"]:
        fig_decomp(pd.DataFrame(results["decomposition"]), fig_dir)
    if results["heatmap"]:
        fig_heatmap(pd.DataFrame(results["heatmap"]), fig_dir)


# --------------------------------------------------------------------------- LaTeX numbers
TOPIC_MACRO = {
    "Economy & employment": "Economy", "Public finances": "Finances",
    "Pensions & social": "Social", "Immigration & asylum": "Immigration",
    "Europe & sovereignty": "Europe", "Climate & energy": "Climate",
    "Health & health crisis": "Health", "Institutions & democracy": "Institutions",
    "International & defence": "Defence", "Digital, AI & information": "Digital",
}
PARL_MACRO = {"FR_AN": "FRAN", "FR_SEN": "FRSEN", "UK": "UK", "US": "US", "IT": "IT",
              "DE": "DE", "ALL": "ALL"}


def _fmt(x: float | None, nd: int = 2, sign: bool = False) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "$-$") if s.startswith("-") else s


def write_latex_numbers(results: dict, path: Path = C.OUTPUT_DIR / "numbers.tex") -> None:
    r"""Write every number quoted in the paper as a LaTeX macro, straight from results.json.

    Naming: \S<Topic><Parl> slope, \L<Topic><Parl> / \H<Topic><Parl> CI bounds,
    \P<Topic><Parl> p-value; \Dec<Total|Comp|Within><Parl> decomposition;
    \WithinShare<Parl> (%); \R<Check><Topic> robustness slopes;
    \RNmain (speeches), \RTtenk / \RTmain (seconds), \TopicFone (macro-F1).
    """
    def mac(name: str, value: str) -> str:
        return r"\newcommand{\%s}{%s}" % (name, value)

    m = results["meta"]
    lines = ["% AUTO-GENERATED by emo.report.write_latex_numbers from results/results.json.",
             "% Do not edit by hand.",
             mac("RNmain", f"{m['n_speeches']:,}".replace(",", "{,}")),
             mac("RTtenk", _fmt(m.get("runtime_seconds_10k"), 0)),
             mac("RTmain", _fmt(m.get("runtime_seconds"), 0))]
    f1 = [r["value"] for r in results["fairness"]
          if r["metric"] == "topic_macro_f1" and r["parliament"] == "ALL"]
    lines.append(mac("TopicFone", _fmt(f1[0] if f1 else None)))
    audit = [r["value"] for r in results["fairness"]
             if r["metric"] == "topic_audit_precision"]
    lines.append(mac("TopicAudit", f"{100 * audit[0]:.0f}" if audit else "n/a"))
    for r in results["fairness"]:
        if r["metric"] == "topic_macro_f1" and r["parliament"] != "ALL":
            lines.append(mac(f"TopicFone{PARL_MACRO[r['parliament']]}", _fmt(r["value"])))
    for r in results["topic_slopes"]:
        key = TOPIC_MACRO[r["topic"]] + PARL_MACRO[r["parliament"]]
        lines += [mac(f"S{key}", _fmt(r["slope_per_decade"], sign=True)),
                  mac(f"L{key}", _fmt(r["ci_low"], sign=True)),
                  mac(f"H{key}", _fmt(r["ci_high"], sign=True)),
                  mac(f"P{key}", _fmt(r["p_value"], 3))]
    for r in results["decomposition"]:
        p = PARL_MACRO[r["parliament"]]
        lines += [mac(f"DecTotal{p}", _fmt(r["total_change"], sign=True)),
                  mac(f"DecComp{p}", _fmt(r["composition"], sign=True)),
                  mac(f"DecWithin{p}", _fmt(r["within"], sign=True))]
        if abs(r["total_change"] or 0) > 1e-9:
            lines.append(mac(f"WithinShare{p}", f"{100 * r['within'] / r['total_change']:.0f}"))
    for r in results["robustness"]:
        chk = "".join(w.capitalize() for w in re.split(r"[^A-Za-z]+", r["check"]) if w)
        lines.append(mac(f"R{chk}{TOPIC_MACRO[r['topic']]}",
                         _fmt(r["slope_per_decade"], sign=True)))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
