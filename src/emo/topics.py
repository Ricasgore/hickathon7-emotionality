# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# Licensed under the GNU Lesser General Public License v3 (see LICENSE).
"""Assign every parliamentary speech to one of the 10 target themes (or ``Other``).

No pre-trained model is used. The method is weak supervision + self-training:

1. **Seed lexicons** (``topic_seeds.json``): the official Hi!ckathon theme dictionary
   (50 terms x 10 themes in FR / EN / IT) plus hand-written country-specific seeds, each
   with a weight (expression 1.5, word 1.0, polysemous 0.5, ubiquitous 0.1). Terms are
   matched with light inflection (plural / Italian vowel endings), accent-insensitive,
   acronyms case-sensitive.
2. **Weak labels**: a speech whose seed evidence is strong and concentrated on one theme
   gets that theme (``topic_method = 'seed'``). Speeches with no seed hit at all form the
   ``Other`` (procedural / off-theme) class.
3. **Self-training**: a TF-IDF (word 1-2-grams + char 3-5-grams, language token prepended)
   + multinomial logistic regression is trained on the confidently seeded speeches and
   classifies every remaining speech (``topic_method = 'clf'``). A speech whose best
   posterior is below ``min_prob`` is sent to ``Other``.

Public functions: ``fit_topic_model``, ``predict_topics``, ``load_or_train``. ``Other`` must be excluded from the 10-theme analysis.
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SEEDS_PATH = os.path.join(HERE, "topic_seeds.json")

TOPICS: List[str] = [
    "Economy & employment", "Public finances", "Pensions & social",
    "Immigration & asylum", "Europe & sovereignty", "Climate & energy",
    "Health & health crisis", "Institutions & democracy", "International & defence",
    "Digital, AI & information",
]
OTHER = "Other"
CLASSES: List[str] = TOPICS + [OTHER]

# Short codes, handy for figures / the website.
TOPIC_SHORT: Dict[str, str] = {
    "Economy & employment": "Economy", "Public finances": "Finances",
    "Pensions & social": "Social", "Immigration & asylum": "Immigration",
    "Europe & sovereignty": "Europe", "Climate & energy": "Climate",
    "Health & health crisis": "Health", "Institutions & democracy": "Institutions",
    "International & defence": "Defence", "Digital, AI & information": "Digital",
}

SOURCE_LANG = {
    "assemblee": "fr", "senat": "fr", "fr_an": "fr", "fr_sen": "fr",
    "uk_commons": "en", "us_congress": "en", "uk": "en", "us": "en",
    "italy": "it", "it": "it", "italia": "it", "camera": "it",
}
_STOP = {
    "fr": {"le", "la", "les", "des", "est", "et", "que", "pour", "dans", "une", "nous", "pas", "du"},
    "en": {"the", "and", "of", "to", "is", "that", "for", "in", "we", "this", "it", "are", "be"},
    "it": {"il", "di", "che", "per", "non", "della", "sono", "del", "gli", "una", "questo", "anche", "e"},
}
MAX_CHARS = 3000  # texts are truncated (they are <= ~2,500 chars in the corpus anyway)


# ----------------------------------------------------------------------------- text utils
def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


_PUNCT_SPACE = re.compile(r"[’'`´\-–—_/]")


def normalize(text: str, lower: bool = True) -> str:
    """Accent-free, apostrophes/hyphens as spaces, optionally lower-cased."""
    s = _strip_accents(str(text)[:MAX_CHARS])
    s = _PUNCT_SPACE.sub(" ", s)
    return s.lower() if lower else s


def detect_language(texts: pd.Series, sources: Optional[pd.Series] = None) -> pd.Series:
    """Language code per speech: from ``source`` when known, otherwise stopword counts."""
    out = pd.Series(index=texts.index, dtype=object)
    if sources is not None:
        out[:] = sources.astype(str).str.lower().map(SOURCE_LANG)
    todo = out.isna()
    if todo.any():
        def _guess(t: str) -> str:
            toks = re.findall(r"[a-zàèéìòù]+", str(t).lower()[:800])
            scores = {k: sum(w in v for w in toks) for k, v in _STOP.items()}
            return max(scores, key=scores.get)
        out[todo] = texts[todo].map(_guess)
    return out


# ----------------------------------------------------------------------------- seeds
_TOKEN = re.compile(r"[A-Za-z0-9&.]+")


def _stem(tok: str, lang: str) -> str:
    """Very light, deterministic inflection folding (plurals / Italian vowel endings)."""
    if not tok.isalpha():
        return tok
    if lang == "it":
        return tok[:-1] if len(tok) >= 5 and tok[-1] in "aeio" else tok
    if len(tok) < 4:
        return tok
    if lang == "en" and tok.endswith(("sses", "xes", "ches", "shes")):
        return tok[:-2]
    if tok[-1] in "sx" and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def _tokens(text: str, lang: str, lower: bool = True) -> List[str]:
    s = normalize(text, lower=lower)
    toks = [t.strip(".") for t in _TOKEN.findall(s)]
    toks = [t for t in toks if t]
    return [_stem(t, lang) for t in toks] if lower else toks


def _is_acronym(term: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9&.]{2,}s?", term.strip()))


@dataclass
class SeedMatcher:
    """Greedy longest-match lookup of seed n-grams on stemmed tokens.

    ``table[lang][tuple_of_stems]`` -> list of (topic index, weight). Acronyms (``NHS``,
    ``TVA``, ``AI``...) are matched case-sensitively on the raw tokens (``acro[lang]``).
    """
    table: Dict[str, Dict[Tuple[str, ...], List[Tuple[int, float]]]] = field(default_factory=dict)
    acro: Dict[str, Dict[str, List[Tuple[int, float]]]] = field(default_factory=dict)
    max_len: int = 1

    @classmethod
    def from_json(cls, path: str = SEEDS_PATH) -> "SeedMatcher":
        if not os.path.exists(path):
            raise FileNotFoundError(
                f"{path} not found. It is built from the organisers' theme dictionary, which is "
                "not redistributed: put it in data/ and run `python src/emo/build_seeds.py`.")
        with open(path, encoding="utf-8") as f:
            seeds = json.load(f)["seeds"]
        m = cls()
        for lang in ("fr", "en", "it"):
            tab: Dict[Tuple[str, ...], List[Tuple[int, float]]] = {}
            acr: Dict[str, List[Tuple[int, float]]] = {}
            for ti, topic in enumerate(TOPICS):
                for term, w in seeds[topic][lang]:
                    if _is_acronym(term):
                        key = normalize(term, lower=False).rstrip("s") if term.endswith("s") and \
                            term[:-1].isupper() else normalize(term, lower=False)
                        acr.setdefault(key, []).append((ti, float(w)))
                        continue
                    toks = tuple(_tokens(term, lang))
                    if toks:
                        tab.setdefault(toks, []).append((ti, float(w)))
                        m.max_len = max(m.max_len, len(toks))
            m.table[lang], m.acro[lang] = tab, acr
        return m

    def score_one(self, text: str, lang: str) -> np.ndarray:
        lang = lang if lang in self.table else "en"
        v = np.zeros(len(TOPICS), dtype=np.float32)
        tab, acr, L = self.table[lang], self.acro[lang], self.max_len
        toks = _tokens(text, lang)
        i, n = 0, len(toks)
        while i < n:
            for k in range(min(L, n - i), 0, -1):
                hit = tab.get(tuple(toks[i:i + k]))
                if hit is not None:
                    for ti, w in hit:
                        v[ti] += w
                    i += k
                    break
            else:
                i += 1
        if acr:
            for t in _TOKEN.findall(normalize(text, lower=False)):
                t = t.strip(".")
                hit = acr.get(t) or (acr.get(t[:-1]) if t.endswith("s") else None)
                if hit:
                    for ti, w in hit:
                        v[ti] += w
        return v

    def explain(self, text: str, lang: str) -> List[Tuple[str, str, float]]:
        """List of (matched seed stem, theme, weight) for one speech (for auditing)."""
        lang = lang if lang in self.table else "en"
        tab, acr, L = self.table[lang], self.acro[lang], self.max_len
        toks = _tokens(text, lang)
        out, i, n = [], 0, len(toks)
        while i < n:
            for k in range(min(L, n - i), 0, -1):
                hit = tab.get(tuple(toks[i:i + k]))
                if hit is not None:
                    out += [(" ".join(toks[i:i + k]), TOPIC_SHORT[TOPICS[ti]], w) for ti, w in hit]
                    i += k
                    break
            else:
                i += 1
        for t in _TOKEN.findall(normalize(text, lower=False)):
            t = t.strip(".")
            hit = acr.get(t) or (acr.get(t[:-1]) if t.endswith("s") else None)
            if hit:
                out += [(t, TOPIC_SHORT[TOPICS[ti]], w) for ti, w in hit]
        return out

    def mask_one(self, text: str, lang: str) -> str:
        """Text (lower-cased tokens) with every seed occurrence removed (for validation)."""
        lang = lang if lang in self.table else "en"
        tab, acr, L = self.table[lang], self.acro[lang], self.max_len
        raw = [t.strip(".") for t in _TOKEN.findall(normalize(text, lower=False))]
        raw = [t for t in raw if t]
        toks = [_stem(t.lower(), lang) for t in raw]
        keep = np.ones(len(raw), dtype=bool)
        i, n = 0, len(toks)
        while i < n:
            for k in range(min(L, n - i), 0, -1):
                if tuple(toks[i:i + k]) in tab:
                    keep[i:i + k] = False
                    i += k
                    break
            else:
                if raw[i] in acr or (raw[i].endswith("s") and raw[i][:-1] in acr):
                    keep[i] = False
                i += 1
        return " ".join(t.lower() for t, k in zip(raw, keep) if k)

    def score(self, texts: pd.Series, langs: pd.Series) -> np.ndarray:
        """Weighted seed hits, shape (n, 10)."""
        if len(texts) == 0:
            return np.zeros((0, len(TOPICS)), dtype=np.float32)
        return np.vstack([self.score_one(t, l) for t, l in
                          zip(texts.astype(str).tolist(), langs.astype(str).tolist())])


def weak_labels(S: np.ndarray, min_weight: float = 1.0, min_share: float = 0.6
                ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (label index or -1, share of top theme, total weight)."""
    total = S.sum(1)
    top = S.argmax(1)
    topw = S.max(1)
    share = np.divide(topw, total, out=np.zeros_like(topw), where=total > 0)
    lab = np.where((topw >= min_weight) & (share >= min_share), top, -1)
    return lab, share, total


# ----------------------------------------------------------------------------- model
@dataclass
class TopicModel:
    matcher: SeedMatcher
    word_vec: TfidfVectorizer
    char_vec: TfidfVectorizer
    clf: LogisticRegression
    min_weight: float = 1.5
    min_share: float = 0.6
    min_prob: float = 0.45
    train_info: dict = field(default_factory=dict)

    def features(self, texts: pd.Series, langs: pd.Series):
        docs = _docs(texts, langs)
        return sparse.hstack([self.word_vec.transform(docs), self.char_vec.transform(docs)]).tocsr()


def _docs(texts: pd.Series, langs: pd.Series) -> List[str]:
    return [f"__{l}__ " + normalize(t) for t, l in zip(texts.astype(str), langs.astype(str))]


PARLIAMENT_LANG = {"FR_AN": "fr", "FR_SEN": "fr", "UK": "en", "US": "en", "IT": "it", "DE": "de"}


def _langs(df: pd.DataFrame, texts: pd.Series) -> pd.Series:
    """Language per row: ``language`` column, else ``parliament``, else ``source``/stopwords."""
    if "language" in df.columns and df["language"].notna().all():
        return df["language"].astype(str).str.lower()
    if "parliament" in df.columns and df["parliament"].isin(PARLIAMENT_LANG).all():
        return df["parliament"].map(PARLIAMENT_LANG)
    return detect_language(texts, df.get("source"))


def _text_col(df: pd.DataFrame) -> pd.Series:
    for c in ("clean_text", "text"):
        if c in df.columns:
            return df[c].fillna("")
    raise KeyError("no text column (expected 'clean_text')")


def fit_topic_model(df_train: pd.DataFrame, max_other: Optional[int] = None,
                    random_state: int = 0, verbose: bool = False) -> TopicModel:
    """Fit the seed matcher + self-trained TF-IDF / logistic-regression classifier."""
    t0 = time.time()
    texts = _text_col(df_train)
    langs = _langs(df_train, texts)
    matcher = SeedMatcher.from_json()
    S = matcher.score(texts, langs)
    # stricter threshold for training labels than for final seed assignment
    lab, share, total = weak_labels(S, min_weight=1.5, min_share=0.7)
    y = np.full(len(texts), -2)
    y[lab >= 0] = lab[lab >= 0]
    other_idx = np.where(total < 0.5)[0]  # no or only ubiquitous seeds
    n_themed = int((lab >= 0).sum())
    rng = np.random.default_rng(random_state)
    cap = max_other if max_other is not None else max(n_themed // 3, 200)
    if len(other_idx) > cap:
        other_idx = rng.choice(other_idx, cap, replace=False)
    y[other_idx] = len(TOPICS)  # index of OTHER
    keep = y >= 0
    docs = _docs(texts[keep], langs[keep])
    word_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.5, sublinear_tf=True,
                               max_features=120_000, token_pattern=r"(?u)\b\w\w+\b")
    char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=3,
                               sublinear_tf=True, max_features=120_000)
    X = sparse.hstack([word_vec.fit_transform(docs), char_vec.fit_transform(docs)]).tocsr()
    clf = LogisticRegression(C=4.0, max_iter=300, class_weight="balanced")
    clf.fit(X, y[keep])
    info = {
        "n_rows": int(len(texts)), "n_train": int(keep.sum()), "n_seed_labelled": n_themed,
        "n_other_train": int(len(other_idx)),
        "class_counts": {CLASSES[k]: int(v) for k, v in zip(*np.unique(y[keep], return_counts=True))},
        "fit_seconds": round(time.time() - t0, 2),
    }
    if verbose:
        print("[topics] fit", info)
    return TopicModel(matcher, word_vec, char_vec, clf, train_info=info)


def predict_topics(model: TopicModel, df: pd.DataFrame) -> pd.DataFrame:
    """Return a DataFrame indexed like df with columns topic, topic_prob, topic_method.

    ``topic`` is one of the 10 theme labels or ``Other`` (procedural / off-theme, to be
    excluded from the 10-theme analysis). ``topic_method`` is ``'seed'`` when the seed
    lexicon is conclusive, ``'clf'`` when the classifier decided.
    """
    texts = _text_col(df)
    langs = _langs(df, texts)
    S = model.matcher.score(texts, langs)
    lab, share, total = weak_labels(S, model.min_weight, model.min_share)
    P = model.clf.predict_proba(model.features(texts, langs))
    classes = list(model.clf.classes_)
    full = np.zeros((len(texts), len(CLASSES)))
    full[:, classes] = P
    c_arg = full.argmax(1)
    c_prob = full.max(1)
    seed_mask = lab >= 0
    topic_idx = np.where(seed_mask, lab, c_arg)
    topic_idx = np.where(~seed_mask & (c_prob < model.min_prob), len(TOPICS), topic_idx)
    prob = np.where(seed_mask, np.maximum(share, full[np.arange(len(texts)), np.clip(lab, 0, None)]),
                    c_prob)
    out = pd.DataFrame({
        "topic": [CLASSES[i] for i in topic_idx],
        "topic_prob": np.clip(prob, 0, 1).astype(float),
        "topic_method": np.where(seed_mask, "seed", "clf"),
    }, index=df.index)
    return out


# ----------------------------------------------------------------------------- caching
def _default_paths() -> Tuple[str, str]:
    train, italy = os.path.join(ROOT, "data", "x_train_final.csv"), os.path.join(ROOT, "data", "x_Italia.csv")
    try:  # use the shared config if it defines paths
        from . import config  # type: ignore
        train = getattr(config, "MAIN_FILE", train)
        italy = getattr(config, "ITALY_FILE", italy)
    except Exception:
        pass
    return str(train), str(italy)


def sample_training_corpus(per_source: int = 8_000, random_state: int = 0) -> pd.DataFrame:
    """Random sample of speeches per source from the training files (chunked read)."""
    train, italy = _default_paths()
    parts = []
    rng = np.random.default_rng(random_state)
    if os.path.exists(train):
        n_by_src = 217_474  # approx size of each source; only used for the sampling rate
        frac = min(1.0, per_source / n_by_src)
        for ch in pd.read_csv(train, usecols=["clean_text", "source"], chunksize=200_000):
            parts.append(ch[rng.random(len(ch)) < frac])
    if os.path.exists(italy):
        frac = min(1.0, per_source / 438_394)
        for ch in pd.read_csv(italy, usecols=["clean_text"], chunksize=100_000):
            ch = ch[rng.random(len(ch)) < frac].copy()
            ch["source"] = "italia"
            parts.append(ch)
    if not parts:
        raise FileNotFoundError("no training data found in data/")
    return pd.concat(parts, ignore_index=True)


def load_or_train(cache_dir: str = "results/cache", df_train: Optional[pd.DataFrame] = None,
                  verbose: bool = True) -> TopicModel:
    """Load the cached model, or fit it (on ``df_train`` if given, else a training sample).

    For the live 10k-row run, pass ``df_train=df`` (the rows being analysed): fitting takes
    ~10 s, whereas sampling the full training files takes about a minute of disk reads.
    """
    import joblib

    path = os.path.join(cache_dir, "topic_model.joblib")
    if os.path.exists(path):
        try:
            return joblib.load(path)
        except Exception as e:  # stale cache (e.g. version change): refit
            if verbose:
                print(f"[topics] cache unreadable ({e}); refitting")
    if df_train is None:
        df_train = sample_training_corpus()
    model = fit_topic_model(df_train, verbose=verbose)
    os.makedirs(cache_dir, exist_ok=True)
    joblib.dump(model, path, compress=3)
    return model


if __name__ == "__main__":  # smoke test: python -m emo.topics [path] [nrows]
    import sys

    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "sample_x_test.csv")
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10_000
    t = time.time()
    d = pd.read_csv(p, nrows=n, usecols=lambda c: c in ("id", "clean_text", "source", "date"))
    m = fit_topic_model(d, verbose=True)
    r = predict_topics(m, d)
    print(r.topic.value_counts(), r.topic_method.value_counts(), sep="\n")
    print(f"total {time.time() - t:.1f}s for {len(d)} rows")
