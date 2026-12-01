# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Single entry point: where is parliamentary emotionality rising beyond the topic?

Usage::

    python run_pipeline.py --nrows 10000                 # stratified sample of data/
    python run_pipeline.py --input data/sample_x_test.csv  # any file in the same format
    python run_pipeline.py                               # full corpus

Steps: load & clean -> emotionality index E -> topics -> fixed-effects topic slopes ->
shift-share decomposition -> robustness & fairness -> results/results.json + results/figures/.
CPU only, no pre-trained model.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import pandas as pd  # noqa: E402

from emo import config as C  # noqa: E402
from emo import data, decompose, emotion, model, report, robustness  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--nrows", type=int, default=None,
                   help="number of speeches (stratified by parliament); default: all")
    p.add_argument("--input", type=str, default=None,
                   help="optional single CSV in the x_train_final.csv format")
    p.add_argument("--no-classifier", action="store_true",
                   help="use the keyword fallback instead of the topic classifier")
    p.add_argument("--no-robustness", action="store_true", help="skip robustness checks")
    p.add_argument("--no-figures", action="store_true", help="skip figures")
    p.add_argument("--out", type=str, default=None,
                   help="results JSON (default: results/results.json for the main run, "
                        "results/results_n<N>.json for small samples)")
    p.add_argument("--seed", type=int, default=C.RANDOM_SEED)
    return p.parse_args()


def output_paths(args: argparse.Namespace) -> tuple[Path, Path]:
    """Main run (full corpus or >= MAIN_MIN_ROWS) -> results.json + results/figures/;
    small runs (e.g. the live 10k check) -> results_n<N>.json + results/figures/n<N>/, so they
    never overwrite the frozen numbers quoted in the paper and on the site."""
    small = args.input is not None or (args.nrows is not None and args.nrows < C.MAIN_MIN_ROWS)
    tag = f"n{args.nrows}" if args.nrows else "input"
    out = Path(args.out) if args.out else (
        C.OUTPUT_DIR / f"results_{tag}.json" if small else C.RESULTS_PATH)
    return out, (C.FIG_DIR / tag if small else C.FIG_DIR)


def main() -> None:
    args = parse_args()
    out_path, fig_dir = output_paths(args)
    t0 = time.perf_counter()
    timings: dict[str, float] = {}

    def lap(name: str, start: float) -> float:
        now = time.perf_counter()
        timings[name] = round(now - start, 2)
        print(f"[{name}] {timings[name]:.1f}s")
        return now

    t = time.perf_counter()
    raw = data.harmonise(data.load_raw(args.nrows, args.input, args.seed))
    df = data.clean(raw)
    if args.nrows is not None and args.input is None:
        df = data.stratify(df, args.nrows, args.seed)
    print(f"[data] {len(df)} speeches kept out of {len(raw)} read; "
          f"{df['parliament'].value_counts().to_dict()}")
    t = lap("load", t)

    df = emotion.add_emotion_index(df)
    df, topic_source = model.assign_topics(df, use_classifier=not args.no_classifier)
    print(f"[topics] source={topic_source}; assigned={df['topic'].notna().mean():.0%}")
    t = lap("topics", t)

    df = model.add_design(df)
    df["E_resid"] = model.residualise(df)
    slopes = model.estimate_all(df)
    dec = decompose.decompose(df)
    t = lap("model", t)

    rob = (pd.DataFrame(columns=["check", "topic", "slope_per_decade", "ci_low", "ci_high"])
           if args.no_robustness else robustness.run_robustness(df, args.seed))
    fair = robustness.fairness(raw, df, robustness.load_topic_eval())
    t = lap("robustness", t)

    total = round(time.perf_counter() - t0, 2)
    if args.nrows == 10000 and not (args.no_robustness or args.no_figures):
        report.write_runtime_10k(total, timings)
    results = report.build_results(df, slopes, dec, rob, fair, {
        "topic_source": topic_source,
        "va_source": df.attrs.get("va_source", "nrc_lexicon"),
        "n_read": int(len(raw)),
        "runtime_seconds": total,
        "runtime_breakdown": timings,
        "nrows_arg": args.nrows,
        "cpu_count": os.cpu_count(),
        "cleaning": {"min_words": C.MIN_WORDS, "min_lexicon_hits": C.MIN_LEXICON_HITS},
    })
    report.write_results(results, out_path)
    if not args.no_figures:
        report.make_figures(results, fig_dir)
    lap("figures", t)
    if out_path == C.RESULTS_PATH:
        report.write_latex_numbers(results)
    print(f"[done] {total:.1f}s -> {out_path}")


if __name__ == "__main__":
    main()
