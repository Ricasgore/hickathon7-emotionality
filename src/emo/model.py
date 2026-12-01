# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Fixed-effects models of topic-specific trends in emotionality.

Main specification (pooled over parliaments)::

    E_i = sum_k beta_k * 1[topic_i = k] * trend_i + gamma' X_i
          + alpha_{topic_i x parliament_i} + eps_i,      trend = (year - 2000) / 10

* ``alpha_{topic x parliament}`` absorbs the *level* of emotionality of each topic in
  each parliament: what "the topic alone explains" (immigration is always hotter than
  public accounts, and more so in some parliaments than in others).
* ``X`` are form controls (length, lexicon coverage, register...), so a slope cannot come
  from speeches simply getting shorter or more lexicon-covered.
* ``beta_k`` is the within-topic change of E per decade, in within-parliament SD: the
  rise *beyond* the topic level. Standard errors are clustered by parliament x year
  (speeches of the same parliament-year share agenda shocks).

Relative specification: adding ``parliament x year`` fixed effects absorbs every common
shock (elections, crises, changes in transcription), so only differences between topic
slopes are identified; we report each slope as a deviation from the average topic slope
("rising faster than the rest of the parliament's debates").

No speaker or party identifiers are provided in the data, so speaker fixed effects cannot
be included; `topic x parliament` and `parliament x year` effects are the finest feasible.
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
import pyfixest as pf
from scipy import stats

from . import config as C

SLOPE_PREFIX = "slope_"
# Singleton fixed-effect groups (e.g. a topic seen once in a parliament) are dropped by
# pyfixest, as they carry no within-group information; the notice is not actionable.
warnings.filterwarnings("ignore", message=r".*singleton fixed effect", category=UserWarning)


# --------------------------------------------------------------------------- topics
# KEYWORD FALLBACK ----------------------------------------------------------------
# Used with --no-classifier, or if the `emo.topics` classifier fails.
# Counts occurrences of the multilingual theme-dictionary terms in each speech.
@lru_cache(maxsize=1)
def _theme_terms() -> dict[str, list[str]]:
    """Read FR/EN/IT terms of each theme from the official theme dictionary."""
    sheets = pd.read_excel(C.THEMES_FILE, sheet_name=None, header=None)
    terms: dict[str, list[str]] = {}
    for topic, (_, sheet) in zip(C.TOPICS, sorted(sheets.items())):
        header_row = sheet.index[sheet.astype(str).apply(
            lambda r: r.str.contains("English", case=False)).any(axis=1)][0]
        body = sheet.iloc[header_row + 1:, 1:4]   # FR, EN, IT columns
        words = {str(w).strip().lower() for w in body.values.ravel()
                 if isinstance(w, str) and len(w.strip()) >= 3}
        terms[topic] = sorted(words)
    return terms


def keyword_topics(df: pd.DataFrame) -> pd.DataFrame:
    """Fallback topic assignment by dictionary keyword counts.

    Returns the same columns as `emo.topics.predict_topics`: topic, topic_prob,
    topic_method ('seed'). Speeches with no keyword get topic = NaN (unassigned).
    """
    text = df["text"].str.lower()
    counts = {}
    for topic, words in _theme_terms().items():
        pattern = r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b"
        counts[topic] = text.str.count(pattern)
    M = pd.DataFrame(counts, index=df.index)
    tot = M.sum(axis=1)
    out = pd.DataFrame(index=df.index)
    out["topic"] = M.idxmax(axis=1).where(tot > 0)
    out["topic_prob"] = (M.max(axis=1) / tot.replace(0, np.nan)).fillna(0.0)
    out["topic_method"] = "seed"
    return out


def assign_topics(df: pd.DataFrame, use_classifier: bool = True) -> tuple[pd.DataFrame, str]:
    """Attach topic columns, using the self-trained classifier when it is available."""
    source = "keyword_fallback"
    topics = None
    if use_classifier:
        try:
            from . import topics as T
            # Small runs (live 10k check) self-train on the analysed rows when no cached
            # model exists (~40 s); large runs use B's default training sample.
            # Separate caches so a small run never reuses the main model and vice versa.
            small = len(df) < C.MAIN_MIN_ROWS
            cache = C.CACHE_DIR / ("topics_small" if small else "topics_main")
            model = T.load_or_train(str(cache), df_train=df if small else None)
            topics = T.predict_topics(model, df)
            source = "classifier"
        except Exception as exc:  # noqa: BLE001 - any failure -> documented fallback
            print(f"[topics] classifier unavailable ({type(exc).__name__}: {exc}); "
                  "using keyword fallback")
    if topics is None:
        topics = keyword_topics(df)
    out = df.drop(columns=["topic", "topic_prob", "topic_method"], errors="ignore")
    out = out.join(topics[["topic", "topic_prob", "topic_method"]])
    out.loc[~out["topic"].isin(C.TOPICS), "topic"] = np.nan
    out.attrs = dict(df.attrs)
    return out, source


# --------------------------------------------------------------------------- design
def add_design(df: pd.DataFrame) -> pd.DataFrame:
    """Trend, slope regressors, cluster ids and standardised controls."""
    out = df.copy()
    out["trend"] = (out["year"] - C.TREND_BASE_YEAR) / 10.0
    out["parl_year"] = out["parliament"] + "_" + out["year"].astype(str)
    out["topic_parl"] = out["topic"].astype(str) + "_" + out["parliament"]
    for j, t in enumerate(C.TOPICS):
        out[f"{SLOPE_PREFIX}{j}"] = (out["topic"] == t).astype(float) * out["trend"]
    for c in C.CONTROLS:
        if c in out:
            x = out[c].astype(float)
            out[f"ctl_{c}"] = ((x - x.mean()) / (x.std() or 1.0)).fillna(0.0)
    out.attrs = dict(df.attrs)
    return out


def control_terms(df: pd.DataFrame) -> list[str]:
    return [f"ctl_{c}" for c in C.CONTROLS
            if f"ctl_{c}" in df and df[f"ctl_{c}"].std() > 0]


@dataclass
class SlopeResult:
    """Topic slopes (per decade) with covariance, for one estimation."""
    coef: pd.Series        # index = topic label
    vcov: pd.DataFrame
    n: pd.Series           # speeches per topic in the estimation sample
    nobs: int
    df_resid: int

    def table(self, parliament: str = "ALL") -> pd.DataFrame:
        se = np.sqrt(np.diag(self.vcov.values))
        tcrit = stats.t.ppf(0.975, max(self.df_resid, 1))
        tval = self.coef.values / np.where(se > 0, se, np.nan)
        return pd.DataFrame({
            "topic": self.coef.index, "parliament": parliament,
            "slope_per_decade": self.coef.values,
            "se": se,
            "ci_low": self.coef.values - tcrit * se,
            "ci_high": self.coef.values + tcrit * se,
            "p_value": 2 * stats.t.sf(np.abs(tval), max(self.df_resid, 1)),
            "n": self.n.reindex(self.coef.index).fillna(0).astype(int).values,
        })


def _fit(df: pd.DataFrame, y: str, slopes: list[str], fe: str,
         vcov: dict | str):
    rhs = " + ".join(slopes + control_terms(df))
    return pf.feols(f"{y} ~ {rhs} | {fe}", data=df, vcov=vcov)


def _slopes_present(df: pd.DataFrame, min_n: int) -> list[int]:
    counts = df["topic"].value_counts()
    return [j for j, t in enumerate(C.TOPICS)
            if counts.get(t, 0) >= min_n and df.loc[df["topic"] == t, "year"].nunique() > 1]


def estimate_slopes(df: pd.DataFrame, y: str = "E", relative: bool = False,
                    cluster: str = "parl_year", min_n: int = 20,
                    fe_extra: str | None = None) -> SlopeResult:
    """Estimate topic x trend slopes on the topic-assigned speeches of `df`.

    relative=False: absolute within-topic slopes (FE topic x parliament).
    relative=True : FE topic x parliament + parliament x year; slopes reported as
                    deviations from the unweighted mean topic slope.
    """
    d = df[df["topic"].notna() & df[y].notna()]
    present = _slopes_present(d, min_n)
    d = d[d["topic"].isin([C.TOPICS[j] for j in present])]
    names = [f"{SLOPE_PREFIX}{j}" for j in present]
    labels = [C.TOPICS[j] for j in present]
    fe = "topic_parl"
    if relative:
        fe += " + parl_year"
    if fe_extra:
        fe += f" + {fe_extra}"
    vc: dict | str = {"CRV1": cluster} if cluster else "hetero"
    regs = names[1:] if relative else names   # one slope is collinear with parl x year
    fit = _fit(d, y, regs, fe, vc)
    b_all, V_all = fit.coef(), fit._vcov
    idx = [list(b_all.index).index(r) for r in regs]
    b = b_all.values[idx]
    V = np.asarray(V_all)[np.ix_(idx, idx)]
    if relative:
        # slopes relative to reference (= 0) -> deviations from the mean topic slope
        k = len(names)
        A = np.vstack([np.zeros(k - 1), np.eye(k - 1)]) - np.full((k, k - 1), 1.0 / k)
        b, V = A @ b, A @ V @ A.T
    n = d["topic"].value_counts()
    return SlopeResult(pd.Series(b, index=labels), pd.DataFrame(V, labels, labels),
                       n, int(fit._N), int(fit._N - len(b_all)))


def estimate_all(df: pd.DataFrame, y: str = "E", **kw) -> pd.DataFrame:
    """Pooled ('ALL') and per-parliament slope tables of the main specification."""
    tabs = [estimate_slopes(df, y, **kw).table("ALL")]
    for p in [p for p in C.PARLIAMENT_ORDER if p in set(df["parliament"])]:
        sub = df[df["parliament"] == p]
        try:
            kw_p = dict(kw)
            kw_p.setdefault("cluster", "parl_year")
            tabs.append(estimate_slopes(sub, y, **kw_p).table(p))
        except Exception as exc:  # noqa: BLE001 - small samples may be singular
            print(f"[model] {p}: skipped ({type(exc).__name__}: {exc})")
    return pd.concat(tabs, ignore_index=True)


def residualise(df: pd.DataFrame, y: str = "E") -> pd.Series:
    """E net of parliament x year effects and form controls (keeps topic variation)."""
    d = df[df[y].notna()]
    ctl = " + ".join(control_terms(d)) or "1"
    fit = pf.feols(f"{y} ~ {ctl} | parl_year", data=d)
    res = pd.Series(np.nan, index=df.index)
    res.loc[d.index] = fit.resid()
    return res
