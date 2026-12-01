> The present code is developed during a contest called « HI!CKATHON » organized at the
> request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center

# Where is emotionality rising in parliament?

**Scientific Excellence Award, Hi! PARIS Hi!ckathon #7 "AI & Democracy"** (Task 2, Topic 1)

📄 [Research paper (2 pages)](paper/emotionality_paper.pdf) · 📘 [White Book (1 page)](paper/white_book.pdf) · 🌐 [Interactive platform: Parliamentary Emotion Observatory](https://ricasgore.github.io/hickathon7-emotionality/)

## The question

Parliamentary debate seems to be getting more emotional. That rise can mean two very
different things. Parliaments may simply spend more time on themes that are always heated,
such as immigration or health crises (a change of *agenda*). Or the same themes may be
debated more emotionally than before (a change of *political culture*). Only the second
says something about how democracies deliberate, and it is invisible in raw averages because
each theme has its own emotional level. We ask: **on which of 10 policy themes is
emotionality rising, beyond what the theme alone explains?**

## Method

Data: 199,004 speeches from five chambers in four countries: French National Assembly and
Senate, UK House of Commons, US Congress, Italian Parliament (1988-2026). No speaker or
party identifiers are used.

- **10-theme classification without a pre-trained model.** Weighted seed lexicons give weak
  labels to unambiguous speeches, then a TF-IDF + logistic regression classifier, trained on
  them, labels the rest (macro-F1 0.71 against held-out seed labels; 81% correct in a manual
  audit).
- **Emotionality index.** Speech-level arousal (calm to excited) from the NRC-VAD lexicon,
  z-scored within each parliament so that effects are comparable across languages. Valence
  extremity and a valence/arousal principal component are used as robustness checks.
- **Fixed-effects models.** Theme-specific trends per decade, net of theme × parliament
  levels and of the form of speeches (length, lexicon coverage, lexical diversity, ...). A
  stricter variant adds parliament × year effects, which absorb every common shock.
- **Decomposition and robustness.** An exact shift-share decomposition splits the aggregate
  change into composition (more time on hot themes) and within-theme intensification.
  Results are checked leaving out each parliament, without controls, with two-way
  clustering, and against a placebo with permuted years.

The whole pipeline runs on a laptop CPU: 10,000 speeches end to end in about 70 s.

## Key findings

1. **Emotionality rises within 9 of the 10 themes**, net of each theme's usual level in each
   parliament. The steepest rise is on Health & health crisis: **+0.12 SD per decade**
   (95% CI [+0.09, +0.15]). Europe & sovereignty is the only theme without a significant
   rise (+0.02, p = 0.13).
2. **It is intensification, not agenda.** Across parliaments, mean emotionality rose by
   +0.13 SD between the first and last five years of each record: **82%** of it (+0.10 SD)
   comes from the same themes getting hotter, and only +0.02 SD from more time spent on hot
   themes.
3. **Beyond the general rise**, only Health rises significantly faster than the average
   theme once parliament × year shocks are absorbed (+0.04 SD per decade). The UK Commons
   shows the strongest increases (Digital +0.30, Immigration +0.20), while Italy cools on
   Europe (-0.10).

Estimates are descriptive, not causal. All numbers come from
[`results/results.json`](results/results.json) and [`results/numbers.tex`](results/numbers.tex).

![Within-theme change in emotionality per decade](results/figures/fig_slopes.png)

![Composition vs within-theme decomposition](results/figures/fig_decomp.png)

## Repository

```
paper/          final paper and White Book (PDF)
src/emo/        pipeline: data, topics, emotion, model, decompose, robustness, report
run_pipeline.py single entry point
notebooks/      01 exploratory analysis, 02 pipeline walkthrough (outputs kept)
results/        aggregated results (JSON), LaTeX number macros, figures
docs/           interactive website (GitHub Pages, D3, no build step)
```

## Reproduce

The speech corpus and the official theme dictionary were provided by the Hi!ckathon
organisers and **are not redistributed here** (contest rules). They are available via the
organisers.

```bash
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
# put the organiser files in data/: x_train_final.csv, x_Italia.csv,
# dictionnaire_thematiques_parlement.xlsx
python src/emo/build_seeds.py               # builds the topic seed lexicon
python run_pipeline.py --nrows 10000        # quick check (~70 s)
python run_pipeline.py --nrows 200000       # main run (~12 CPU-minutes)
```

The figures can be rebuilt from the published aggregates alone, without any data:

```bash
python -c "import sys; sys.path.insert(0, 'src'); from emo import report; report.figures_from_file()"
```

## Team

DJEDDOU Kaïs, MAHE Gregory, JOHNSON Clovis, GOUDEDRANCHE Antoine, PAULI Philipp

## Acknowledgements

We thank Hi! PARIS, HEC Paris and Institut Polytechnique de Paris for organising the
Hi!ckathon, as well as the jury, the mentors and the partners for their time and feedback.

## How to cite

```bibtex
@misc{hickathon7_emotionality_2026,
  title  = {Heating up on almost every theme: where parliamentary emotionality rises
            beyond the topic},
  author = {Djeddou, Ka{\"\i}s and Mahe, Gregory and Johnson, Clovis and
            Goudedranche, Antoine and Pauli, Philipp},
  year   = {2026},
  note   = {Hi! PARIS Hi!ckathon \#7 (AI \& Democracy), Scientific Excellence Award},
  url    = {https://github.com/Ricasgore/hickathon7-emotionality}
}
```

## Licence

GNU Lesser General Public License v3 ([`LICENSE`](LICENSE), which incorporates the GPL v3
in [`COPYING`](COPYING)).
