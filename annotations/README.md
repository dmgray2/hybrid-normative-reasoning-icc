# annotations/

| File in `draft/` | Contents |
|---|---|
| `al_mahdi_master_gold_v0_5_21.xlsx` | **The gold standard.** 48 facts from the Al Mahdi narrative, each with its factor family and subtype, attributes, fact status, and quotation(s) from the narrative. 17 facts have reference values for the legal classification (`ref_*` columns): legal eligibility, evidentiary status, mitigation finding (6 mitigating, 5 not mitigating, 6 undetermined), basis for a not-mitigating finding, and reasons for no finding. The other 31 bear on gravity, culpability or context. The `gold_legal_status` column holds the older single labels (8 mitigating, 9 not mitigating, 1 potentially mitigating), kept for comparison only. The workbook's change-log sheet records every edit. |
| `factors_v2.csv` | The rule notebook's development fixture: 48 hand-coded facts from seven ICC sentencing judgments (Al Mahdi, Al Hassan, Ntaganda, Katanga, Ongwen, Bemba, Lubanga), used only to test the rules. It is not part of the gold. |

Five reference values rest on a decision by the authors rather than on the judgment alone (F01, F02, F07, F08,
F25; reasons in `scripts/pipeline_v1_7/judgment_rows_v1.json`). Every score is also reported with them set aside.

Rules: legal labels and reference values never enter a prompt. Rule outputs and project decisions never go into
`gold_legal_status`. Every quotation in the gold was checked by script against the narrative.

## AI assistance

This README was drafted with the use of AI (Claude, Anthropic) and checked by hand.
