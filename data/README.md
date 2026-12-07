# data/

| File in `raw/` | Contents |
|---|---|
| `cases_pilot_variant_ids_revised_v0_5_4.xlsx` | **The three narratives the models read**: sheet `cases_v2`, rows `BASE_C`, `BASE_N` and `BASE_D`, column `model_input_text`. `CHANGES_cases_v0_5_4.md` says how it was made from v0.5.3 (the version used during the study): rows for manipulations that were never run, and an editing-guide sheet, were removed; the three narratives are unchanged. |
| `narrative_blocks_v10.xlsx` | The sentence inventory: the 73 sentences with their original block, gold facts and factor subtypes; their positions in the three orders (sheets "Chronological (C)", "Non-chronological (N)", "Dispersed (D)"); and the ordering measures. `scripts/pipeline_v1_7/build_narratives.py` rebuilds the narratives from it. |
| `cases_v2_excel_woorkbook.xlsx` | The rule notebook's development case registry (seven ICC cases). The notebook looks for this exact file name, misspelling included. Not used to score anything. |

Variant IDs (`BASE_C`, `BASE_N`, `BASE_D`) must never change: the gold, the prompts and the scores are joined on
them. C = chronological, N = non-chronological, D = dispersed.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. The case narratives were
constructed with the assistance of Claude and GPT 5.5 and edited by hand.
