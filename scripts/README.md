# scripts/

Run everything from the repository root, in the environment from `environment.yml`.

| Script | What it does |
|---|---|
| `rescore_all.sh` | Recomputes every result from the saved answers (validation, rule layer, scoring; nine models, both conditions) into a new folder and compares each file with the saved one. No API calls. Exit status 0 if all are identical. |
| `run_api_calls.sh` | Makes every API call of the study. `--dry-run` sends nothing. Calls that already have an answer are skipped. Costs money without `--dry-run`. |
| `make_results_summary.py` | Headline numbers for the four GPT models, both conditions → `results_summary_2026-11-24.csv` |
| `make_gemini_summary.py` | Headline numbers for the five Gemini models, hybrid and (Argon) direct → `results_summary_gemini_2026-11-29.csv`. It replaced `make_gemini_hybrid_summary.py` (→ `results_summary_gemini_hybrid_2026-11-28.csv`), which is kept because the published figures were made from its output. |
| `make_per_answer_scores_v2.py` | One row per model answer, for the statistics → `analysis/r_analysis_v2_2026-11-29/per_answer_*_v2.csv` |
| `make_fact_level_scores_v2.py` | One row per answer and in-scope fact → `analysis/r_analysis_v2_2026-11-29/fact_level_v2.csv` |
| `pipeline_v1_7/` | The pipeline itself: narratives, prompts, API runner, validation, rule layer, scoring and checks. See its README. |

The summary scripts read only, compute means of the per-order scores, and do no statistical tests. Each takes the
name of a new output file and refuses to overwrite an existing one.

The two shell scripts replace the dated run scripts used during the study, which made the same calls and scores in
several batches.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used for
select coding, but all scripts were designed and created by the authors and checked by hand as well.
