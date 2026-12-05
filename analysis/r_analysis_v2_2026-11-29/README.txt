Public-repository note (2026-12-05): the files below were made by the authors on 2026-11-29 and are unchanged.
Run the R scripts from this folder, after restoring the R packages with renv (renv.lock and .Rprofile are at the
repository root). The Python files they read are rebuilt by scripts/make_per_answer_scores_v2.py and
scripts/make_fact_level_scores_v2.py, which were checked on 2026-12-05 to reproduce them exactly. The R scripts
themselves were not re-run for the public repository.

Per-answer scores, v2 (2026-11-29, evening, home PC). Same as the folder "Per-answer scores 2026-11-29"
except that the Gemini 4 Argon DIRECT runs (Abhin, repo commit 7e14933) are added.

What changed from v1:
- per_answer_direct_v2.csv: 45 rows (v1: 36) = 4 GPT models + Gemini 4 Argon, x 3 orders x 3 replicates.
- fact_level_v2.csv: 2,142 rows = 126 answers x 17 facts (v1: 1,989 = 117 answers).
- per_answer_hybrid_v2.csv: identical to v1 (81 rows).
- Checked: apart from the 9 Argon direct answers, every v2 file is byte-identical to v1.
- Made by scripts/make_per_answer_scores_v2.py and make_fact_level_scores_v2.py (repo copies in scripts/),
  run from the repo root with python -I. They stop unless they reproduce the existing scorer outputs.
- R scripts: same as v1, but read the _v2 files. analysis_4's caption now says only Argon was run direct.
  analysis_3's per-fact grid now shows every model run in both conditions (GPT models + Argon).
  Comment in analysis_1 Part B updated. Run order: 1, then 2, 3, 4 (3 and 4 need analysis_1's results_A).
- analysis_1, 2, 3 and 4 were re-run here (R 4.6.1, seed 20261129; lme4 2.1.0).
- analysis_2_mixed_models.R now uses every model run in both conditions (4 GPT + Gemini 4 Argon), found
  from the data. The other Gemini models (hybrid only) stay out. Model 1 is also refitted on the GPT models
  alone as a check; that check reproduces the v1 results_E exactly. results_E has a 'models' column.
- Adding Argon shifts the random draws in analysis_1, so the GPT direct intervals on 12 facts moved by
  about 0.01 from v1. No means changed.

Cautions (as v1): one case, three orders, so the 9 answers per model and condition are not independent cases.
Rules were developed on this case. Scores are automatic, not checked by hand. Gemini 4 Argon reports no
thinking-token count.

analysis_5_fact_grid_arrows.R (added 2026-11-29): makes figure_fact_grid_arrows.pdf, the per-fact grid
used in the appendix. Larger text, no colour legend or caption inside the PDF (the caption is in the
LaTeX), and an arrow by each fact: up = reference finding mitigating; down = not mitigating or undetermined.
Version 2 of these files adds the Gemini 4 Argon direct run (3 replicates x 3 orders).

AI assistance
This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used for
select coding, but all scripts were designed and created by the authors and checked by hand as well.
