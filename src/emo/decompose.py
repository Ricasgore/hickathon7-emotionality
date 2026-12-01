# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Shift-share decomposition of the change in mean emotionality.

Mean E in period t is  E_t = sum_k s_kt * m_kt  (s = topic share of speeches, m = mean E
of the topic; unassigned speeches form an extra "Other" category so shares sum to 1).
Between the first period (0) and the last period (1)::

    E_1 - E_0 = sum_k (s_k1 - s_k0) * (m_k0 + m_k1)/2     <- composition
              + sum_k (m_k1 - m_k0) * (s_k0 + s_k1)/2     <- within-topic

The symmetric (midpoint) weights make the two parts add up exactly, with no interaction
term and no arbitrary choice of base period.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

PERIOD_YEARS = 5   # length of the first / last window, in years


def _shift_share(d0: pd.DataFrame, d1: pd.DataFrame, y: str) -> dict[str, float]:
    cats = sorted(set(d0["cat"]) | set(d1["cat"]))
    s0 = d0["cat"].value_counts(normalize=True).reindex(cats, fill_value=0.0)
    s1 = d1["cat"].value_counts(normalize=True).reindex(cats, fill_value=0.0)
    m0 = d0.groupby("cat")[y].mean().reindex(cats)
    m1 = d1.groupby("cat")[y].mean().reindex(cats)
    # a category absent in one period contributes only through its share
    m0, m1 = m0.fillna(m1), m1.fillna(m0)
    comp = float(((s1 - s0) * (m0 + m1) / 2).sum())
    within = float(((m1 - m0) * (s0 + s1) / 2).sum())
    total = float(d1[y].mean() - d0[y].mean())
    return {"total_change": total, "composition": comp, "within": within}


def decompose(df: pd.DataFrame, y: str = "E",
              period_years: int = PERIOD_YEARS) -> pd.DataFrame:
    """Per-parliament decomposition between its first and last `period_years` years,
    plus an 'ALL' row = equal-weight average of the parliament rows."""
    d = df[df[y].notna()].copy()
    d["cat"] = d["topic"].fillna("Other")
    rows = []
    for p in [p for p in C.PARLIAMENT_ORDER if p in set(d["parliament"])]:
        g = d[d["parliament"] == p]
        y0, y1 = int(g["year"].min()), int(g["year"].max())
        if y1 - y0 < 2 * period_years - 1:
            period_years_p = max(1, (y1 - y0 + 1) // 3)
        else:
            period_years_p = period_years
        a = g[g["year"] < y0 + period_years_p]
        b = g[g["year"] > y1 - period_years_p]
        if len(a) < 30 or len(b) < 30:
            continue
        r = _shift_share(a, b, y)
        rows.append({"parliament": p, "period_start": y0, "period_end": y1,
                     "window_years": period_years_p, "n_start": len(a), "n_end": len(b),
                     **r})
    out = pd.DataFrame(rows)
    if len(out):
        avg = out[["total_change", "composition", "within"]].mean()
        out = pd.concat([out, pd.DataFrame([{
            "parliament": "ALL", "period_start": int(out["period_start"].min()),
            "period_end": int(out["period_end"].max()), "window_years": period_years,
            "n_start": int(out["n_start"].sum()), "n_end": int(out["n_end"].sum()),
            **avg.to_dict()}])], ignore_index=True)
    return out


def within_share(dec: pd.DataFrame) -> float:
    """Share of the pooled change explained by within-topic change (NaN if ~0 change)."""
    row = dec[dec["parliament"] == "ALL"]
    if row.empty or abs(row["total_change"].iloc[0]) < 1e-9:
        return float("nan")
    return float(row["within"].iloc[0] / row["total_change"].iloc[0])
