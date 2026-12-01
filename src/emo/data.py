# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Loading, harmonisation, cleaning and stratified sampling of the speech corpus.

The raw files hold one speech per physical line (checked: line count = rows + 1), which
lets us draw a random sample of a 2 GB CSV in a second by seeking to random byte offsets
instead of parsing the whole file. A line drawn this way is the one *following* a random
offset, so its probability is proportional to the length of the previous line, which is
independent of its own content: the sample is effectively uniform.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

csv.field_size_limit(2**31 - 1)
# About half of the FR speeches are procedural one-liners dropped by `clean`, so we
# over-sample before cleaning and cut to exact per-parliament sizes afterwards.
OVERSAMPLE = 3.2

KEEP_COLS = (
    [C.TEXT_COL, C.DATE_COL, C.SOURCE_COL, "id",
     C.VALENCE_LEXICON, C.AROUSAL_LEXICON, C.LEXICON_HITS,
     C.VALENCE_TARGET, C.AROUSAL_TARGET]
    + C.CONTROLS + C.EXTRA_COLS
)


# --------------------------------------------------------------------------- reading
def _header(path: Path) -> list[str]:
    with open(path, encoding="utf-8", newline="") as f:
        return next(csv.reader(f))


def _usecols(path: Path) -> list[str]:
    header = _header(path)
    return [c for c in dict.fromkeys(KEEP_COLS) if c in header]


def _sample_lines(path: Path, k: int, rng: np.random.Generator) -> pd.DataFrame:
    """Draw about `k` random records of a one-record-per-line CSV by byte seeking."""
    header = _header(path)
    size = path.stat().st_size
    offsets = np.sort(rng.integers(0, size, size=int(k * 1.05) + 10))
    lines: dict[int, bytes] = {}
    with open(path, "rb") as f:
        for off in offsets:
            f.seek(int(off))
            f.readline()                      # skip the partial line
            pos = f.tell()
            line = f.readline()
            if line and pos not in lines:
                lines[pos] = line
    buf = io.StringIO(b"".join(lines.values()).decode("utf-8", errors="replace"))
    df = pd.read_csv(buf, header=None, names=header, usecols=_usecols(path),
                     on_bad_lines="skip", engine="c")
    # offsets were sorted for sequential reads: shuffle before trimming the surplus
    return df.sample(frac=1.0, random_state=int(rng.integers(1 << 31))).head(k)


def _read_full(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, usecols=_usecols(path), engine="c")


def _read_file(path: Path, n: int | None, rng: np.random.Generator,
               source: str | None = None) -> pd.DataFrame:
    df = _read_full(path) if n is None else _sample_lines(path, n, rng)
    if source is not None:
        df[C.SOURCE_COL] = source
    if "id" not in df.columns:
        df["id"] = [f"{source}_{i}" for i in range(len(df))]
    return df


def load_raw(nrows: int | None = None, input_path: str | Path | None = None,
             seed: int = C.RANDOM_SEED) -> pd.DataFrame:
    """Load speeches.

    * `input_path` given: read that single file (same format as `x_train_final.csv`),
      keeping the first `nrows` rows if requested (used for the live 10k-row run).
    * otherwise: read the HFactory files in `data/`. With `nrows`, draw a sample
      stratified by parliament (equal allocation, so every parliament has enough
      speeches for its own estimates); without it, read everything.
    """
    rng = np.random.default_rng(seed)
    if input_path is not None:
        path = Path(input_path)
        df = pd.read_csv(path, usecols=_usecols(path), nrows=nrows, engine="c")
        if C.SOURCE_COL not in df.columns:
            df[C.SOURCE_COL] = "italia"
        return df

    files = [(C.MAIN_FILE, None)]
    if C.ITALY_FILE.exists():
        files.append((C.ITALY_FILE, "italia"))
    if nrows is None:
        return pd.concat([_read_file(p, None, rng, s) for p, s in files], ignore_index=True)

    # Over-sample, then cut to exactly nrows / n_parliaments per parliament.
    n_parl = 4 + int(C.ITALY_FILE.exists())
    per = int(np.ceil(nrows / n_parl))
    parts = [_read_file(C.MAIN_FILE, int(per * 4 * OVERSAMPLE), rng)]
    if C.ITALY_FILE.exists():
        parts.append(_read_file(C.ITALY_FILE, int(per * OVERSAMPLE), rng, "italia"))
    df = pd.concat(parts, ignore_index=True)
    return df


# --------------------------------------------------------------------------- cleaning
def harmonise(df: pd.DataFrame) -> pd.DataFrame:
    """Common column names / types across parliaments."""
    out = df.copy()
    out["parliament"] = out[C.SOURCE_COL].map(C.SOURCE_TO_PARLIAMENT)
    out["language"] = out["parliament"].map(C.PARLIAMENT_LANGUAGE)
    out["date"] = pd.to_datetime(out[C.DATE_COL], errors="coerce")
    out["year"] = out["date"].dt.year
    out["text"] = out[C.TEXT_COL].fillna("").astype(str)
    out["n_words"] = np.expm1(out["log_n_words"]) if "log_n_words" in out else np.nan
    out["id"] = out["id"].astype(str)
    out["chamber"] = np.where(out["parliament"] == "FR_SEN", "upper", "lower")
    # Valence / arousal: targets if present, lexicon scores otherwise (see emotion.py).
    has_target = C.AROUSAL_TARGET in out and out[C.AROUSAL_TARGET].notna().any()
    out["valence"] = out[C.VALENCE_TARGET] if has_target else out[C.VALENCE_LEXICON]
    out["arousal"] = out[C.AROUSAL_TARGET] if has_target else out[C.AROUSAL_LEXICON]
    out.attrs["va_source"] = "target" if has_target else "nrc_lexicon"
    return out.drop(columns=[C.TEXT_COL], errors="ignore")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Drop unusable speeches.

    * unknown parliament / missing year / year outside [YEAR_MIN, YEAR_MAX];
    * fewer than MIN_WORDS words: procedural one-liners ("The sitting is open") carry
      no topic and their lexicon score rests on a handful of words;
    * fewer than MIN_LEXICON_HITS words matched by the emotion lexicon (score defaults
      to the neutral 0.5 otherwise, which would bias E towards neutrality).
    """
    attrs = dict(df.attrs)
    keep = (
        df["parliament"].notna()
        & df["year"].between(C.YEAR_MIN, C.YEAR_MAX)
        & (df["n_words"] >= C.MIN_WORDS)
        & df["arousal"].notna()
    )
    if C.LEXICON_HITS in df:
        keep &= np.expm1(df[C.LEXICON_HITS]) >= C.MIN_LEXICON_HITS - 1e-6
    out = df.loc[keep].drop_duplicates("id").reset_index(drop=True)
    out["year"] = out["year"].astype(int)
    out.attrs = attrs
    out.attrs["n_before_cleaning"] = int(len(df))
    # share of speeches kept by cleaning, per parliament (before any stratified cut)
    out.attrs["kept_share"] = (keep.groupby(df["parliament"]).mean()).round(4).to_dict()
    return out


def stratify(df: pd.DataFrame, nrows: int, seed: int = C.RANDOM_SEED) -> pd.DataFrame:
    """Equal-allocation sample by parliament (smaller parliaments kept whole)."""
    attrs = dict(df.attrs)
    groups = list(df.groupby("parliament"))
    per = int(np.ceil(nrows / max(len(groups), 1)))
    parts = [g.sample(min(per, len(g)), random_state=seed) for _, g in groups]
    out = pd.concat(parts, ignore_index=True)
    if len(out) > nrows:
        out = out.sample(nrows, random_state=seed)
    out = out.reset_index(drop=True)
    out.attrs = attrs
    return out


def load_speeches(nrows: int | None = None, input_path: str | Path | None = None,
                  seed: int = C.RANDOM_SEED) -> pd.DataFrame:
    """Full loading step: read -> harmonise -> clean -> (stratified) sample."""
    raw = load_raw(nrows, input_path, seed)
    df = clean(harmonise(raw))
    if nrows is not None and input_path is None:
        df = stratify(df, nrows, seed)
    return df
