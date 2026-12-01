# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Paths, column names and constants shared by the whole pipeline."""
from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "results"
CACHE_DIR = OUTPUT_DIR / "cache"
FIG_DIR = OUTPUT_DIR / "figures"
RESULTS_PATH = OUTPUT_DIR / "results.json"
RUNTIME_10K_PATH = OUTPUT_DIR / "runtime_10k.json"
# Runs on fewer rows than this are "checks" and write to separate files (see run_pipeline).
MAIN_MIN_ROWS = 100_000

# Raw files provided by the organisers (not redistributed; see README). The main file holds FR (both chambers), UK and US;
# Italy comes as a separate file without `id` / `source` columns.
MAIN_FILE = DATA_DIR / "x_train_final.csv"
ITALY_FILE = DATA_DIR / "x_Italia.csv"
THEMES_FILE = DATA_DIR / "dictionnaire_thematiques_parlement.xlsx"

# --------------------------------------------------------------------------- parliaments
# Map raw `source` values to the parliament codes of the results contract.
SOURCE_TO_PARLIAMENT = {
    "assemblee": "FR_AN",
    "senat": "FR_SEN",
    "uk_commons": "UK",
    "us_congress": "US",
    "italia": "IT",
    "bundestag": "DE",
}
PARLIAMENT_LANGUAGE = {
    "FR_AN": "fr", "FR_SEN": "fr", "UK": "en", "US": "en", "IT": "it", "DE": "de",
}
PARLIAMENT_ORDER = ["FR_AN", "FR_SEN", "UK", "US", "IT", "DE"]

# --------------------------------------------------------------------------- topics
# The 10 target themes (English labels, same order as the theme dictionary sheets).
TOPICS = [
    "Economy & employment",
    "Public finances",
    "Pensions & social",
    "Immigration & asylum",
    "Europe & sovereignty",
    "Climate & energy",
    "Health & health crisis",
    "Institutions & democracy",
    "International & defence",
    "Digital, AI & information",
]

# --------------------------------------------------------------------------- columns
TEXT_COL = "clean_text"
DATE_COL = "date"
SOURCE_COL = "source"

# Target valence / arousal (human-like chunk scores). They are absent from the training
# file we received; if they appear (e.g. a y_train file is merged), they are used first.
VALENCE_TARGET = "valence_chunks_weighted_mean"
AROUSAL_TARGET = "arousal_chunks_weighted_mean"
# Lexicon-based fallbacks computed by the organisers (NRC VAD lexicon, per speech).
VALENCE_LEXICON = "nrc_V_mean"
AROUSAL_LEXICON = "nrc_A_mean"
LEXICON_COVERAGE = "nrc_word_coverage"
LEXICON_HITS = "nrc_hit_count_log"

# Companion measures used as controls. They capture form, not emotion, so that the
# topic slopes are not driven by changes in speech length or lexicon coverage.
CONTROLS = [
    "log_n_words",             # speech length: longer speeches average out intense words
    "nrc_word_coverage",       # share of words scored by the lexicon (measurement quality)
    "mean_word_length",        # register / technicality of the vocabulary
    "type_token_ratio",        # lexical diversity, mechanically linked to length
    "numeric_token_fraction",  # figures-heavy, technical speeches
    "native_bracketed_stage_density",  # stage directions: procedural transcript noise
    "mean_words_per_sentence", # syntactic complexity / written vs. oral register
]

# Columns read from disk (text + date + source + scores + controls); glove_* are skipped.
EXTRA_COLS = [
    "nrc_V_mean_abs_neutral", "nrc_A_mean_abs_neutral", "ctx_high_arousal_fraction",
    "exclamation_density", "question_density", "interruption_cue_present",
]

# --------------------------------------------------------------------------- cleaning
MIN_WORDS = 20          # drop speeches with fewer words (procedural one-liners)
MIN_LEXICON_HITS = 3    # lexicon score needs at least 3 matched words to be meaningful
YEAR_MIN, YEAR_MAX = 1988, 2026
TREND_BASE_YEAR = 2000  # trend = (year - 2000) / 10  -> slopes are per decade

RANDOM_SEED = 42
