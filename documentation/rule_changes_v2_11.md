# Changes of 2026-11-22 (evening): notebook v2.11, prompt v0.14, scorer v1.4, clingo notebook v1.0

Decided by David Gray, 2026-11-22. No rule changes; the Al Mahdi results are identical to v2.10.

## Decisions recorded
- **Unproven threshold grounds: option A.** A detention-conduct or family-circumstances fact that is only alleged and not called
  exceptional is not mitigating (basis threshold_not_met), like an excluded ground: it would not mitigate even if proved. Already
  the behaviour of v2.9-v2.10; no file changed. No effect on Al Mahdi (F07, F08 are established).
- **Extraction keys removed (prompt v0.14).** duress (10 keys), diminished_capacity (4), education and socioeconomic_circumstances
  (coercive_educational_interruption, serious_material_deprivation, material_connection_to_conduct). They restate legal tests and
  would be red herrings for the extractor; none applies to Al Mahdi. The rules that read them (complete-defense modules; the review
  path of S2-PC-01) can no longer be reached from model extractions. See PROMPT_CHANGES_v0_14.md.

## Scorer v1.4 (score_classifications.py; v1.3 kept for comparison)
Corrections made after looking at the GPT-5.4 pilot, applied identically to both conditions and every model:
1. **Matching.** A prediction of the reference row's own subtype covering at least 30% of the gold quotation is preferred to any
   other candidate (was 50%). In the pilot the hybrid's empathy prediction lost F24 to its compensation prediction, whose quotation
   (the door sentence, which F24's excerpt also contains) is longer.
2. **One prediction counts once.** A prediction that best-matches several rows (a merged factor, as the prompt's unit rule asks) is
   scored against its primary row (in scope first, then largest overlap); on other in-scope rows it is still the model's answer; on
   out-of-scope rows it is not scored again (column merged_into).
3. **Duplicate credit** = a separate "mitigating" prediction on a supporting (corroboration_only) row, plus an unmatched
   "mitigating" prediction overlapping a circumstance already credited as mitigating. The old "(n - 1) per multiply-matched
   prediction" term is removed. In the pilot, the hybrid's 0.4 rate came entirely from one merged cooperation factor (F22 + F36),
   counted twice.

## Notebook v2.11
- Settings: extraction prompt v0.14.
- Cell 16 (clingo) repaired for the v2.9-v2.10 rules: the program now declares threshold_subtype and separate_role_subtype, and a
  helper in the reasons rule is renamed `oos` (it shared the name `out` with the undercutter predicate, at another arity).
- Cell 16 now always writes `outputs/clingo_v2_11/`: rules.lp, facts for the gold, the fixture and the truth table, and the Python
  results. With RUN_CLINGO_CHECK = True it also checks parity in place.

## Clingo notebook v1.0 (notebooks/mitigation_clingo_v1_0.ipynb)
- Runs the logic-ready layer as an answer set program (76 rules, 6 constant declarations) with clingo, shows the program with each
  rule's legal source, prints the per-factor table for the gold, walks through F08 step by step, and checks parity with Python.
- Parity: identical derived atoms on the gold (270), the development fixture (340) and the truth table (20,000).
- Not translated: the older Python rule cells; their results enter as facts (old_elig, old_role), as in the Python layer.
