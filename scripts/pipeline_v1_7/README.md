# scripts/pipeline_v1_7/

The scripts of the pipeline, in the order they are used. Read a script's header before relying on it: each
states what it checks and what it does not. Run every command from the repository root with `python -I`
(isolated mode), in the environment from `environment.yml`. `scripts/rescore_all.sh` and
`scripts/run_api_calls.sh` run steps 3 to 6 for every model.

> [!IMPORTANT]
> **`make_dispersed_order.py` needs Python 3.12 or later.** Every other script here also runs under Python 3.11,
> but this one does not reproduce the recorded dispersed order there. Python 3.12 changed how `sum()` adds
> floating-point numbers, and the annealing search compares costs with `<=`, so last-digit differences change
> its path. The script warns and exits with an error when the order differs. `environment.yml` uses Python 3.13.

## Current versions

| Item | File |
|---|---|
| Narratives | `data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx` (rows `BASE_C`, `BASE_N`, `BASE_D`; column `model_input_text`) |
| Sentence inventory | `data/raw/narrative_blocks_v10.xlsx` |
| Extraction prompt | `extraction_kit_v0_9/prompts/extraction_prompt_v0_15.txt` |
| Direct prompt and schema | `extraction_kit_v0_9/prompts/direct_assessment_prompt_v1_2.txt`, `extraction_kit_v0_9/schemas/direct_assessment_schema_v1_2.json` |
| Extraction schema | `extraction_kit_v0_9/schemas/extraction_schema_v0_9.json` |
| Rule notebook | `notebooks/mitigation_pipeline_2_12_gold_v0_5_21.ipynb` |
| Gold standard | `annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx` |
| Taxonomy | `taxonomy/ICC_Mitigation_Factor_Taxonomy_v0_5_5.docx` |

In the commands below, `CASES=data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx`. Variant IDs (`BASE_C`,
`BASE_N`, `BASE_D`) must never change: the gold, the prompts and the scores are joined on them.

## 1. The narratives (`build_narratives.py`, `make_dispersed_order.py`)

```bash
python -I scripts/pipeline_v1_7/build_narratives.py --blocks data/raw/narrative_blocks_v10.xlsx \
  --cases $CASES --out-dir built_narratives_check
python -I scripts/pipeline_v1_7/make_dispersed_order.py --blocks data/raw/narrative_blocks_v10.xlsx \
  --out-dir dispersed_order_check          # Python 3.12+ only; see the note above
```

- `build_narratives.py` (v1.2) rebuilds the three narratives from the sentence positions recorded in the
  inventory, checks them character for character against `$CASES`, and recomputes the ordering measures
  (Kendall's τ against C, dispersal per factor subtype, adjacent sentences from one block), comparing them with
  the inventory's "Ordering metrics" sheet.
- **C** tells the events in order. **N** keeps C's paragraphs whole and reorders them by hand (operation,
  aftermath, background, lead-up). **D** spreads the sentences of each subtype, and of five linked pairs of
  subtypes, evenly through the text, with no two sentences from one original block side by side.
- `make_dispersed_order.py` regenerates D by the simulated annealing that produced it (seed 20261108, 120,000
  swaps) and checks the result against the recorded order.

## 2. Build the prompt files (`extraction_kit_v0_9/format_prompts.py`)

```bash
python -I extraction_kit_v0_9/format_prompts.py \
  --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_15.txt \
  --cases-xlsx $CASES --variants BASE_C,BASE_N,BASE_D --models gpt-api \
  --max-new-tokens 6000 --out-dir formatted_prompts --run-name extraction_v0_15_base
```

For the direct condition use `direct_assessment_prompt_v1_2.txt` and `--run-name direct_v1_2_base`. The prompt
files sent to the models are already in `formatted_prompts/`; rebuilding them gives byte-identical files.
`manifest.json` records SHA-256 fingerprints of the prompt and each narrative. The `gpt-api` files were sent to
both the GPT and the Gemini models.

## 3. Call the models (`run_api_extraction.py`)

```bash
python -I scripts/pipeline_v1_7/run_api_extraction.py \
  --formatted-run formatted_prompts/extraction_v0_15_base \
  --config configs/api_models_gpt54.json --models gpt54 \
  --out-dir runs_api/gpt54_extraction_v0_15 --replicates 3 --dry-run
```

- `--dry-run` lists the calls without sending anything. Remove it to send them.
- Calls that already have an answer are skipped; raw answers are never overwritten.
- API keys are read only from environment variables (`OPENAI_API_KEY`, `GEMINI_API_KEY`).
- Output: `runs_api/<run>/<variant>/<model>/part_1_of_1.rep_<R>.txt` (the raw answer), with `.metadata.json` and
  `.response.json` beside it, and one `run_log.csv` per run.

## 4. Check the extraction answers (`validate_extractions.py`)

```bash
python -I scripts/pipeline_v1_7/validate_extractions.py \
  --results runs_api/gpt54_extraction_v0_15 --cases $CASES \
  --schema extraction_kit_v0_9/schemas/extraction_schema_v0_9.json --out-dir validation/gpt54_extraction_v0_15
```

Checks that each answer is valid JSON, passes the schema, has the right case ID, and quotes the narrative word for
word. Raw answers are never repaired.

## 5. Hybrid condition: run the rules on the extractions (`run_hybrid_rules.py`)

```bash
python -I scripts/pipeline_v1_7/run_hybrid_rules.py \
  --notebook notebooks/mitigation_pipeline_2_12_gold_v0_5_21.ipynb \
  --results runs_api/gpt54_extraction_v0_15 --cases $CASES \
  --aliases scripts/pipeline_v1_7/aliases_v1_3.json --out-dir hybrid/gpt54_v0_15_3reps_v2_12
```

- **Always pass `--notebook`.** The script's built-in default is an older notebook.
- The rules are not copied into the script: it loads the notebook's code cells and calls them on each answer.
- `--invalid-factors drop` is the default: a malformed factor is dropped and listed; the rest are assessed.
- `aliases_v1_3.json` applies exact-match value substitutions (for example `pre_trial` to `before_trial`) before
  the rules, the same for every model. Each substitution is logged in `normalizations.csv`.

## 6. Score both conditions (`score_classifications.py`)

```bash
# hybrid
python -I scripts/pipeline_v1_7/score_classifications.py \
  --variant-gold annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx --cases $CASES \
  --predictions-csv hybrid/gpt54_v0_15_3reps_v2_12/predictions.csv \
  --answers-csv hybrid/gpt54_v0_15_3reps_v2_12/answers.csv --model gpt54 \
  --same-reference BASE_N,BASE_D --judgment-rows scripts/pipeline_v1_7/judgment_rows_v1.json \
  --out-dir classification/gpt54_hybrid_v0_15_3reps_s15
# direct
python -I scripts/pipeline_v1_7/score_classifications.py \
  --variant-gold annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx --cases $CASES \
  --direct-results runs_api/gpt54_direct_v1_2 --model gpt54 \
  --schema extraction_kit_v0_9/schemas/direct_assessment_schema_v1_2.json \
  --same-reference BASE_N,BASE_D --judgment-rows scripts/pipeline_v1_7/judgment_rows_v1.json \
  --out-dir classification/gpt54_direct_v1_2_3reps_s15
```

- `--model` is the model folder name inside `runs_api/<run>/<variant>/` (`gemini` for every Gemini run).
- The same scorer serves both conditions. It scores the finding (and the other separated fields) against the
  gold's `ref_*` reference values, never weight.
- Finding accuracy is the share of the 17 in-scope facts given the reference finding; a missed in-scope fact
  counts as incorrect. `missing_matches` counts gold facts no answer covers, out of all 48.
- `--same-reference BASE_N,BASE_D` reuses BASE_C's reference rows for the other two orders, after checking that
  every gold quotation occurs word for word in that order's narrative.
- `--judgment-rows` also writes `*_excluding_judgment_rows` files, with the five decision-dependent rows set aside.
- Read `scores_by_model_and_order.csv` first, then `reference_rows.csv` (one row per gold fact, with the matched
  answer and the quality of the match).

## Checks after any change

`check_alignment.py` checks that the taxonomy, both prompts, the direct schema, the gold and the notebook agree on
subtypes, fact statuses, output values, attribute keys and version labels. It uses `audit_prompt_vs_rules.py` and
`compare_four_way.py`. On 2026-12-05 it reported 0 errors and 3 notes (all documented differences).

```bash
python -I scripts/pipeline_v1_7/check_alignment.py \
  --taxonomy taxonomy/ICC_Mitigation_Factor_Taxonomy_v0_5_5.docx \
  --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_15.txt \
  --direct-prompt extraction_kit_v0_9/prompts/direct_assessment_prompt_v1_2.txt \
  --direct-schema extraction_kit_v0_9/schemas/direct_assessment_schema_v1_2.json \
  --gold annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx \
  --notebook notebooks/mitigation_pipeline_2_12_gold_v0_5_21.ipynb --cases $CASES --out alignment_check.xlsx
```

`contamination_checks.py` looks in raw answers for quotations from outside the narrative and for real names
from the case.

## Rules that hold everywhere

- Legal labels (`gold_legal_status`, `judicial_treatment`, `ref_*`, weights) never enter prompts or extraction
  inputs. Rule outputs never go into the gold.
- Never infer "not mitigating" from "not established". Missing information is `unknown`.
- Keep every raw answer; record any repair separately. Output folders must not exist already.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used for
select coding, but all scripts were designed and created by the authors and checked by hand as well.
