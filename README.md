# Mitigation Decisions in Hybrid and Large Language Models: code and data

David Miguel Gray (University of Memphis), Thomas M. Powers (University of Delaware) and Abhin Suresh
(University of Delaware)

This repository holds the materials, code and results for the paper below. The study asks how well large
language models (LLMs) classify mitigating circumstances at sentencing in the International Criminal Court (ICC),
under Article 78(1) of the Rome Statute and Rule 145 of the ICC Rules of Procedure and Evidence. It compares two
conditions on the same anonymized case narrative:

- **Hybrid.** An LLM extracts the factual propositions from the narrative. A rule layer written in Python
  (`notebooks/mitigation_pipeline_2_12_gold_v0_5_21.ipynb`) then classifies each one.
- **Direct.** An LLM reads the same narrative and makes the legal assessment itself.

Both conditions answer the same separated questions: legal eligibility, evidentiary status and the mitigation
finding. Weight is never assessed. Both are scored by the same script against the same gold standard.

```bibtex
@inproceedings{grayMitigationDecisionsHybrid2026,
  title     = {Mitigation Decisions in Hybrid and Large Language Models},
  author    = {Gray, David Miguel and Powers, Thomas M. and Suresh, Abhin},
  booktitle = {International Workshop on Verifying Law and Ethics, and Legal Autoformalization ({VLE-LEGATO} 2026), in association with {JURIX} 2026},
  address   = {Toulouse, France},
  year      = {2026},
  month     = dec
}
```

## The study in brief

- **Case.** The narratives are based on the ICC's Judgment and Sentence in *The Prosecutor v. Ahmad Al Faqi Al
  Mahdi* (ICC-01/12-01/15-171, 27 September 2016). They are anonymized: the accused is "Person P", the country
  "Country C", the organization "Organization O".
- **Narratives.** One narrative of 73 sentences in three orders: chronological (`BASE_C`), non-chronological
  (`BASE_N`) and dispersed (`BASE_D`). Every sentence appears once in each order, word for word.
- **Gold standard.** `annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx`: 48 facts. 17 of them have a
  reference finding (6 mitigating, 5 not mitigating, 6 undetermined). For 5 of those 17 (F01, F02, F07, F08,
  F25) the reference rests on a decision by the authors, so every score is also reported with them set aside.
- **Models.** Nine API models (table below), 3 replicates for each of the 3 orders. All nine were run in the
  hybrid condition; five were run in the direct condition.
- **Scoring.** `scripts/pipeline_v1_7/score_classifications.py` matches each answer to the gold facts
  automatically, by quotation overlap and subtype. Matches were not checked by hand.

| Folder name | API model requested | Settings | Conditions |
|---|---|---|---|
| `gpt54` | `gpt-5.4-2026-03-05` | reasoning effort not set (the paper's "none") | hybrid, direct |
| `gpt54med` | `gpt-5.4-2026-03-05` | reasoning effort medium | hybrid, direct |
| `sol` | `gpt-6.2-sol` | reasoning effort medium, JSON mode | hybrid, direct |
| `astra` | `gpt-6.2-astra` | reasoning effort medium, JSON mode | hybrid, direct |
| `gemini` | `gemini-3.5-flash` (the API served Gemini 3.6 Flash) | thinking level medium | hybrid |
| `gemini38med` | `gemini-3.8-flash` | thinking level medium | hybrid |
| `gemini4neonmed` | `gemini-4-neon` | thinking level medium | hybrid |
| `gemini4argonmed` | `gemini-4-argon` | thinking level medium | hybrid, direct |
| `gemini4hydrogenmed` | `gemini-4-hydrogen` | thinking level medium | hybrid |

The GPT settings are in `configs/`. The Gemini configs are not in the repository yet (see `configs/README.md`).

## What is in the repository

| Folder or file | Contents |
|---|---|
| `data/raw/` | The three narratives (`cases_pilot_variant_ids_revised_v0_5_4.xlsx`), the sentence inventory they are built from (`narrative_blocks_v10.xlsx`), and the rule notebook's development registry |
| `annotations/draft/` | The gold standard (v0.5.21) and the rule notebook's development fixture (`factors_v2.csv`) |
| `taxonomy/` | The mitigation-factor taxonomy (v0.5.5: 7 families, 40 subtypes) |
| `extraction_kit_v0_9/` | The two prompts (extraction v0.15, direct v1.2), their JSON schemas, the prompt builder and the prompt-change logs |
| `formatted_prompts/` | The exact prompt files sent to the models, with SHA-256 fingerprints in `manifest.json` |
| `configs/` | API model settings (no keys) |
| `notebooks/` | The rule layer (Python, v2.12), its answer-set (clingo) version, and the figures notebooks |
| `clingo/`, `outputs/` | The clingo program and the rule notebook's exports |
| `scripts/` | The pipeline scripts, the two top-level run scripts and the summary scripts |
| `runs_api/` | Every raw model answer (3 replicates × 3 orders per model and condition), with request metadata |
| `validation/`, `hybrid/`, `classification/` | Structural checks of the extraction answers, the rule layer's output, and the scores |
| `results_summary_*.csv` | Headline numbers per model (made by the scripts in `scripts/`) |
| `analysis/` | Per-answer and per-fact files, the R analyses, and the figure and table files they make |
| `documentation/` | The rule-change logs (v2.9 to v2.11) |
| `environment.yml`, `renv.lock` | The Python and R environments |

Open-weight models and narrative manipulations were planned but not run for this paper. Their materials are not
included.

## Reproducing the results

Run every command from the repository root.

**1. Make the Python environment.**

```bash
conda env create -f environment.yml
conda activate hybrid-normative-reasoning-icc
```

**2. Recompute every score from the saved answers (no API calls, several minutes).**

```bash
bash scripts/rescore_all.sh
```

This reruns validation, the rule layer and the scoring for all nine models into a new folder, then compares
every output file with the saved one. On 2026-12-05 all 175 files were identical.

**3. Rebuild the three narratives and check them.**

```bash
python -I scripts/pipeline_v1_7/build_narratives.py --blocks data/raw/narrative_blocks_v10.xlsx \
    --cases data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx --out-dir built_narratives_check
```

This rebuilds `BASE_C`, `BASE_N` and `BASE_D` character for character, and recomputes their ordering measures
(Kendall's τ against the chronological order, and how evenly each factor's sentences are spread).

**4. Regenerate the dispersed order from its random seed.**

> [!IMPORTANT]
> **`scripts/pipeline_v1_7/make_dispersed_order.py` needs Python 3.12 or later.** The environment in
> `environment.yml` uses Python 3.13, which is fine. Under Python 3.11 or earlier the script produces a
> *different* order, warns, and exits with an error.
>
> The reason: Python 3.12 changed how the built-in `sum()` adds floating-point numbers. The search keeps a swap
> when the new cost is not higher than the current one, so a difference in the last digit of a cost changes which
> swaps are kept. The recorded order was produced under Python 3.12 or later. Checked on 2026-12-05: Python 3.13
> and 3.14 reproduce it exactly; Python 3.11 does not.

```bash
python -I scripts/pipeline_v1_7/make_dispersed_order.py --blocks data/raw/narrative_blocks_v10.xlsx \
    --out-dir dispersed_order_check
```

**5. Rebuild the summaries, the statistics files and the figures.**

```bash
python -I scripts/make_results_summary.py my_results_summary.csv
python -I scripts/make_gemini_summary.py my_gemini_summary.csv
python -I scripts/make_per_answer_scores_v2.py --out-dir my_per_answer
python -I scripts/make_fact_level_scores_v2.py --out-dir my_fact_level
```

Then run `notebooks/figures_stats.ipynb` (see `notebooks/README.md`) and the R scripts in
`analysis/r_analysis_v2_2026-11-29/` (see the README there).

> [!NOTE]
> **One figure in the published paper lacks a point.** The macro-F1 panel of the published `finding_accuracy`
> figure has no Gemini 4 Argon *direct* point (about 0.64). The figures notebook read a Gemini summary made
> before that run. `notebooks/figures_stats.ipynb` reproduces the published figures exactly.
> `notebooks/figures_stats_v1_1.ipynb` includes the point. The finding-accuracy panel is the same in both.

**6. Call the models again (costs money).**

```bash
bash scripts/run_api_calls.sh --dry-run    # lists the calls; sends nothing
```

Calls that already have an answer are skipped. To repeat the study, work on a copy and move aside the `runs_api/`
folders you want to redo. API keys go in a `.env` file at the repository root (`OPENAI_API_KEY`,
`GEMINI_API_KEY`); it is git-ignored, and the scripts never print it.

## Cautions

- **One case.** The three orders are one case, so the 9 answers per model and condition vary only within that case.
- **The rules were developed on the case they are scored on.** The rule layer was written and tested on Al Mahdi
  and on facts from six other ICC sentencing judgments (`annotations/draft/factors_v2.csv`: Al Hassan, Ntaganda,
  Katanga, Ongwen, Bemba and Lubanga). It was then scored on Al Mahdi.
- **The comparison is not symmetric.** The rules encode case law and the authors' decisions; the direct prompt
  supplies only the statutory text.
- **Automatic matching.** Answers are matched to gold facts by script, not by hand.
- **Contamination.** The narratives are anonymized and no tools were given to the models, but the models may still
  know the real case.

## AI assistance

The README files were drafted with the use of AI (Claude, Anthropic) and checked by hand. AI assistance was used
for select coding, but all scripts were designed and created by the authors and checked by hand as well. Scripts
written with AI assistance say so in their header. The case narratives were constructed with the
assistance of Claude and GPT 5.5 and edited by hand.

## License

Code (scripts, notebooks, the clingo program, schemas and configs) is released under the MIT License (`LICENSE`).
Data and research materials (narratives, gold standard, taxonomy, prompts, model answers, results and
documentation) are released under CC BY 4.0 (`LICENSE-DATA.md`, which lists exactly what each license covers).
Please cite the paper above when you use them.
