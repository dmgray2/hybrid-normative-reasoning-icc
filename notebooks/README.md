# notebooks/

| Notebook | What it does |
|---|---|
| `mitigation_pipeline_2_12_gold_v0_5_21.ipynb` | **The rule layer** (v2.12; gold v0.5.21, extraction prompt v0.15, taxonomy v0.5.5). Classifies each factual proposition under Article 78(1) and Rule 145. Runs its own tests on synthetic scenarios, on a development fixture of facts from seven ICC cases, and on the gold. `scripts/pipeline_v1_7/run_hybrid_rules.py` loads its code cells to classify model answers. It exports the logic layer to `outputs/clingo_v2_11/`. |
| `mitigation_clingo_v1_0.ipynb` | The same logic layer as an answer-set program (`clingo/rules_v2_12.lp`, solved with clingo 5.8.3). Checks that clingo derives exactly what the Python rules derive. Run the rule notebook first. |
| `figures_stats.ipynb` | Makes the result figures. This is the version that made the figures in the published paper; it reproduces them exactly. |
| `figures_stats_v1_1.ipynb` | The same, except that it reads `results_summary_gemini_2026-11-29.csv` and writes to `figures_v1_1/`. Its figures include the Gemini 4 Argon direct run, whose macro-F1 point is missing from the published `finding_accuracy` figure. See the note at its top. |
| `rcparams.py` | Plot settings used by both figures notebooks. |

Checked on 2026-12-05 in the environment from `environment.yml`: both rule notebooks run without error and pass all
their tests, the clingo check reports parity on all three fact sets, and the rule notebook's exports match the files
in `outputs/`. `figures_stats.ipynb` reproduces the published figures pixel for pixel, except `macro_f1.pdf`, which
the paper does not use (two cells write that file, so it depends on the order in which they are run).

Run a notebook from this folder (the figures notebooks read `../results_summary_*.csv`). To change a setting, work
on a copy and save it under a new name.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used for
select coding, but all scripts were designed and created by the authors and checked by hand as well.
