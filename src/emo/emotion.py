# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Emotionality index E.

Main definition: **E = arousal z-scored within parliament**.
Arousal (calm <-> excited) is the dimension of affect that measures *intensity*, which is
what "emotionality" means here; valence measures *direction* (negative/positive) and is
used only in a robustness index. Scores are z-scored within each parliament because the
arousal scale is not comparable across languages (lexicon coverage and translation
differ), while *changes over time within a parliament* are. Slopes are therefore read in
within-parliament standard deviations per decade.

Robustness alternatives:
* ``E_valence_abs``: |valence - 0.5| z-scored within parliament (distance from neutral);
* ``E_pc1``: first principal component of (arousal, |valence - 0.5|), standardised
  within parliament, sign fixed so that it loads positively on arousal.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

E_DEFINITION = (
    "E = speech-level arousal (NRC VAD lexicon mean over matched words; targets used "
    "if available), z-scored within parliament. Units: within-parliament SD."
)
E_COLUMNS = ["E", "E_valence_abs", "E_pc1"]


def _z_within(x: pd.Series, groups: pd.Series) -> pd.Series:
    g = x.groupby(groups)
    return (x - g.transform("mean")) / g.transform("std").replace(0, np.nan)


def _pc1_within(a: pd.Series, v: pd.Series, groups: pd.Series) -> pd.Series:
    out = pd.Series(np.nan, index=a.index)
    for _, idx in groups.groupby(groups).groups.items():
        X = np.column_stack([a.loc[idx], v.loc[idx]])
        X = (X - X.mean(0)) / X.std(0).clip(min=1e-12)
        _, vecs = np.linalg.eigh(np.cov(X.T))
        w = vecs[:, -1]
        w = w if w[0] >= 0 else -w
        s = X @ w
        out.loc[idx] = (s - s.mean()) / s.std()
    return out


def add_emotion_index(df: pd.DataFrame) -> pd.DataFrame:
    """Add E (main) and the two robustness indices to `df`."""
    out = df.copy()
    par = out["parliament"]
    val_abs = (out["valence"] - 0.5).abs()
    out["E"] = _z_within(out["arousal"], par)
    out["E_valence_abs"] = _z_within(val_abs, par)
    out["E_pc1"] = _pc1_within(out["arousal"], val_abs, par)
    out.attrs = dict(df.attrs)
    return out
