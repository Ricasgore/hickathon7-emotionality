# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Robustness checks of the pooled topic slopes and fairness diagnostics.

Each check re-estimates the pooled slopes under one change and returns rows
``{check, topic, slope_per_decade, ci_low, ci_high}``:

1. ``alt_E_valence_abs`` / ``alt_E_pc1``: alternative emotionality indices;
2. ``loo_<P>``: leave one parliament out;
3. ``relative_parl_year_fe``: adds parliament x year FE (slopes vs. the average topic);
   replaces the party x parliament check, impossible without party identifiers;
4. ``placebo_permuted_years``: years permuted within parliament -> slopes should vanish;
5. ``high_conf_topics``: only speeches with topic_prob >= 0.5;
6. ``twoway_cluster``: SE clustered by parliament x year and topic x parliament;
7. ``no_controls``: without form controls.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from . import config as C
from .model import SLOPE_PREFIX, add_design, estimate_slopes


def _rows(check: str, fn: Callable[[], object]) -> list[dict]:
    try:
        tab = fn().table()
    except Exception as exc:  # noqa: BLE001 - one failing check must not stop the run
        print(f"[robustness] {check}: skipped ({type(exc).__name__}: {exc})")
        return []
    return [{"check": check, "topic": r.topic,
             "slope_per_decade": float(r.slope_per_decade),
             "ci_low": float(r.ci_low), "ci_high": float(r.ci_high),
             "p_value": float(r.p_value)} for r in tab.itertuples()]


def _permute_years(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = df.copy()
    out["year"] = out.groupby("parliament")["year"].transform(
        lambda s: rng.permutation(s.values))
    return add_design(out.drop(columns=[c for c in out if c.startswith(SLOPE_PREFIX)]))


def run_robustness(df: pd.DataFrame, seed: int = C.RANDOM_SEED) -> pd.DataFrame:
    """Run all checks on a design-ready DataFrame (output of `model.add_design`)."""
    rows: list[dict] = []
    rows += _rows("alt_E_valence_abs", lambda: estimate_slopes(df, "E_valence_abs"))
    rows += _rows("alt_E_pc1", lambda: estimate_slopes(df, "E_pc1"))
    for p in [p for p in C.PARLIAMENT_ORDER if p in set(df["parliament"])]:
        rows += _rows(f"loo_{p}", lambda p=p: estimate_slopes(df[df["parliament"] != p]))
    rows += _rows("relative_parl_year_fe", lambda: estimate_slopes(df, relative=True))
    rows += _rows("placebo_permuted_years",
                  lambda: estimate_slopes(_permute_years(df, seed)))
    rows += _rows("high_conf_topics",
                  lambda: estimate_slopes(df[df["topic_prob"] >= 0.5]))
    rows += _rows("twoway_cluster",
                  lambda: estimate_slopes(df, cluster="parl_year+topic_parl"))
    ctl = [c for c in df if c.startswith("ctl_")]
    rows += _rows("no_controls", lambda: estimate_slopes(df.drop(columns=ctl)))
    return pd.DataFrame(rows)


def fairness(df_raw: pd.DataFrame, df: pd.DataFrame,
             topic_eval: dict | None = None) -> pd.DataFrame:
    """Per-parliament diagnostics of measurement quality and language bias.

    df_raw: harmonised speeches *before* cleaning; df: analysis sample.
    topic_eval: output of `load_topic_eval` (classifier evaluation), optional.
    """
    ev = topic_eval or {}
    per_f1 = ev.get("per_parliament_macro_f1", {})
    rows = []
    for p in [p for p in C.PARLIAMENT_ORDER if p in set(df["parliament"])]:
        r, a = df_raw[df_raw["parliament"] == p], df[df["parliament"] == p]
        metrics = {
            "share_kept_after_cleaning": df.attrs.get("kept_share", {}).get(
                p, len(a) / max(len(r), 1)),
            "lexicon_coverage_mean": float(a[C.LEXICON_COVERAGE].mean()),
            "arousal_raw_mean": float(a["arousal"].mean()),
            "arousal_raw_sd": float(a["arousal"].std()),
            "share_topic_assigned": float(a["topic"].notna().mean()),
        }
        if p in per_f1:
            metrics["topic_macro_f1"] = float(per_f1[p])
        rows += [{"parliament": p, "language": C.PARLIAMENT_LANGUAGE[p], "metric": k,
                  "value": float(v)} for k, v in metrics.items()]
    for key, metric in (("macro_f1", "topic_macro_f1"),
                        ("audit_precision", "topic_audit_precision")):
        if ev.get(key) is not None:
            rows.append({"parliament": "ALL", "language": "all", "metric": metric,
                         "value": float(ev[key])})
    return pd.DataFrame(rows)


def load_topic_eval(path: Path = C.OUTPUT_DIR / "topic_eval.json") -> dict | None:
    """Topic-classifier evaluation (aggregates only), if present.

    Returns {"macro_f1", "per_parliament_macro_f1", "audit_precision"}.
    """
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        ev = json.load(f)
    return {
        "macro_f1": ev.get("macro_f1"),
        "per_parliament_macro_f1": {k: float(v) for k, v in
                                    (ev.get("per_parliament_macro_f1") or {}).items()},
        "audit_precision": (ev.get("manual_audit") or {}).get("precision"),
    }
