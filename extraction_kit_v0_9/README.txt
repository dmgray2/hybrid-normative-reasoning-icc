PROMPT KIT (extraction prompt v0.15, direct prompt v1.2; taxonomy v0.5.5; rule notebook v2.12)

Files
  format_prompts.py                              builds model-ready prompt files and a manifest of exactly what was built
  models.json                                    the two API entries (gpt-api, claude-api); API prompts need no chat template
  prompts/extraction_prompt_v0_15.txt            HYBRID condition: factual extraction only (the rules decide later)
  prompts/direct_assessment_prompt_v1_2.txt      DIRECT condition: the model extracts and assesses, answering the same
                                                 separated questions the rules answer (legal eligibility, evidentiary
                                                 status, mitigation finding; never weight). Article 78(1) and
                                                 Rule 145(1)-(2)(a) are quoted; other legal knowledge is left to the model.
  prompts/PROMPT_CHANGES_v0_15.md                what changed in extraction v0.15
  prompts/PROMPT_CHANGES_v0_12_v1_2.md           what changed in extraction v0.12 and direct v1.2
  schemas/extraction_schema_v0_9.json            JSON schema for extraction answers
  schemas/direct_assessment_schema_v1_2.json     JSON schema for direct-assessment answers

Building the prompt files (from the repository root)
  python -I extraction_kit_v0_9/format_prompts.py --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_15.txt \
      --cases-xlsx data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx --variants BASE_C,BASE_N,BASE_D \
      --models gpt-api --max-new-tokens 6000 --out-dir formatted_prompts --run-name extraction_v0_15_base
  For the direct condition: --prompt extraction_kit_v0_9/prompts/direct_assessment_prompt_v1_2.txt --run-name direct_v1_2_base
  The files sent to the models are in formatted_prompts/; rebuilding gives byte-identical files (checked 2026-12-05).
  manifest.json records a SHA-256 fingerprint of the prompt and of each narrative.

Notes
  - The whole prompt goes in one user message. No tools were given to any model.
  - The narratives are anonymized; no real names of the case appear in either prompt.
  - Gold labels, reference values and judicial treatment never appear in any prompt.
  - Placeholders: <<NARRATIVE>> and <<ANONYMOUS_CASE_ID>> are required; <<EXAMPLE>> and <<PART_NOTE>> are empty here
    (no worked example was inserted, and each narrative was sent whole).
  - format_prompts.py can also wrap prompts in the chat templates of open-weight models. No open-weight model was run
    for the paper, so their entries were removed from models.json.

AI assistance
  This README was drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used for select
  coding, but all scripts were designed and created by the authors and checked by hand as well.
