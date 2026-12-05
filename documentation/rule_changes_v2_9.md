# Changes of 2026-11-22: notebook v2.9, gold v0.5.19, taxonomy v0.5.4, prompts v0.12 / v1.2, scripts v1.4

Source of the changes: `decisions_for_David_2026-11-20_tom.xlsx` (Tom Powers and David Gray), plus three
follow-ups decided in chat on 2026-11-22 (decision 11 = b; the finding values renamed; `threshold_not_met`).
Every file is a new version. Nothing earlier was overwritten except the table fix in gold v0.5.18 (cells unchanged).

## 1. Decisions and how each was implemented

| # | Decision | Implemented in | Effect on the Al Mahdi gold |
|---|---|---|---|
| 1 | (b) Ordinary detention conduct is not a legal dispute; it counts only if exceptional | notebook: LEGAL_DISPUTES emptied; new THRESHOLD_SUBTYPES; new rule S3-DET-02 | F08: conditionally_eligible, satisfied, **not_mitigating**, basis threshold_not_met. Gold label stays `mitigating` (the Chamber credited it), so F08 is a new recorded rule-gold disagreement |
| 2 | (a) Acknowledgment of responsibility counted with the admission | no change (S3-RESP-01 already does this) | F20 unchanged |
| 3 | (b) Family circumstances count only if exceptional | notebook: S3-FAM-02 now gives conditionally_eligible + threshold_not_met (was excluded/legally_excluded, and only when the narrative said "ordinary"); gold F07 reference changed | F07: conditionally_eligible, satisfied, not_mitigating, threshold_not_met |
| 4 | (a) Motive: separate sentencing role | notebook: SEPARATE_ROLE_SUBTYPES = (motive,) | F18: separate_sentencing_role |
| 5 | (b) Offer to pay for the door is a circumstance in its own right | gold F25 reference changed (Rule 145(2)(a)(ii) names efforts to compensate); prompt v0.12 drops related_action from victim_empathy so models extract the offer as compensation | F25: undetermined, conditions_unresolved (rule unchanged) |
| 6 | (a) Volunteered information counts with F22 | notebook: new counting rule S3-COOP-06 (a second cooperation factor with no rule of its own, next to an established cooperation factor an older rule found eligible, supports it) | F36: corroboration_only, rule S3-COOP-06 |
| 7 | (a) The victims' challenge is outside scope | notebook: new predicate `challenge` (claim contested_victim_empathy); never in scope; still undercuts S3-EMP-01 when established | F35: outside_mitigation_scope |
| 8 | (a) Rejected aggravation claims: separate sentencing role | gold F47, F48 references changed | with decision 15: evidence_insufficient + separate_sentencing_role |
| 9 | (a) Reintegration stays conditionally eligible / undetermined | no change | F09 unchanged |
| 10 | Approve the reference values | gold: ref_status = approved, 2026-11-22, on all 48 rows | — |
| 11 | (b) A surrender marked routine stays routine (HP-1) | no change; pinned test kept, comment says decided | — |
| 12 | (a) Surrender + substantive help: both findings (HP-2) | notebook cell 9: mitigating under S2-COOP-01; the surrender's missing timing details are still listed | — |
| 13 | (a) Unproven and retracted admission: no finding (HP-6) | notebook cell 13 | — |
| 14 | (a) Partial and retracted admission: report both reasons (HP-7) | notebook cell 13: new field review_reasons | — |
| 15 | (a) Unproven gravity/culpability claim: both reasons (HP-8) | notebook: evidence_insufficient added beside separate_sentencing_role | F46, F47, F48 |
| 16 | (a) Unmatched extracted items are counted | already the scorer default (--unmatched count) | — |
| 17 | (a) JSON mode for GPT and Gemini | option exists (json_mode in the model config); switch it on in the config for the real runs | — |
| 18 | (a) but off until David says yes | --strip-think stays off by default | — |
| 19 | (b) Drop only the bad factor | run_hybrid_rules.py v1.4: --invalid-factors drop is the default; strict still available | — |

## 2. Vocabulary change (all documents)

- mitigation_finding: `established` → **`mitigating`**, `not_established` → **`not_mitigating`**, `undetermined` unchanged.
  Reason: `not_established` is also a fact status ("the fact was not proven"), and the finding was easy to misread.
- `not_established_basis` → **`not_mitigating_basis`**; values `legally_excluded`, `burden_not_met`, and new
  **`threshold_not_met`** (in scope and established, but short of a threshold the ground needs, such as being exceptional).
- The reasons for no finding are unchanged. A not_mitigating finding gives a basis; only a factor without a finding gives reasons.

## 3. Results

Notebook v2.9 on gold v0.5.19: all 27 cells run, all tests pass.
- Rule output against the reference values: **48 of 48 factors agree in every field** (v2.8: 7 factors differed).
- Derived label against gold_legal_status: 10 of 18 agree (unchanged), 5 have no derived label, 3 recorded
  disagreements: F01, F02 (discretionary grounds the Chamber gave no weight) and F08 (new, decision 1).
- Rows whose result changed, beyond the rename: gold F07, F08, F18, F35, F36, F46, F47, F48 (exactly the decided
  rows); development fixture 9 rows, all family or detention items now below the threshold.
- Truth table: 1758 synthetic scenarios (v2.8: 1164; adds every pair of cooperation factors and motive). No rule
  conflicts, order independence holds.

### Tests whose expected answer changed
- family_circumstances alleged, exceptional false: (excluded, unknown, not_established) → (conditionally_eligible, unknown, not_mitigating)
- family_circumstances established, nothing said: no finding (conditions_unresolved) → not_mitigating, threshold_not_met
- excluded and unproven family circumstances: bases [burden_not_met, legally_excluded] → [burden_not_met, threshold_not_met]
  (the legally_excluded case is now tested on criminal_history)
- detention_conduct irreproachable / exceptional false: no finding (legal_underdetermination) → not_mitigating, threshold_not_met
- LEGAL_DISPUTES: {detention_conduct} → empty
- HP-2, HP-6, HP-7 pinned tests changed as decided; HP-1 kept

### A choice to confirm
A threshold ground that is only **alleged** and not described as exceptional is not_mitigating (threshold_not_met),
like an excluded ground (no prior convictions), because it would not mitigate even if proved. If the claim is also
shown to be unsupported, both bases are reported. Three fixture rows are affected (Bemba, Al Hassan and Ongwen family
circumstances). If David prefers unproven threshold grounds to stay undetermined, it is a one-line change in `_below_threshold`.

## 4. Other documents

- **Gold v0.5.19**: ref values above; column ref_not_established_basis → ref_not_mitigating_basis; finding values
  renamed; ref_status approved; table AlMahdiMasterGold covers A1:AA49 with names matching the header row (fixes the
  Excel repair prompt); print area of the Narrative Gold View kept; Change Log rows added; Rule Disagreements: F09
  and F19 marked resolved (they were fixed in v2.4 and v2.3), F01, F02, F08 added as recorded disagreements.
- **Taxonomy v0.5.4**: victim_empathy no longer includes a bare acknowledgment of harm (recorded as
  harm_acknowledged); `exceptional` added to the attributes of detention_conduct and family_circumstances, with a
  coding note; section 6 gains a note on the separated output model and its values; change-log line; footer.
  The taxonomy has **40 subtypes** (checked by script), as do both prompts and the notebook: the paper's "39" should be corrected.
- **Extraction prompt v0.12**: drops related_action from victim_empathy (decision 5). Nothing else changed.
- **Direct prompt v1.2 and schema v1.2**: finding values and basis renamed; threshold_not_met added and defined
  generally ("counts only above a threshold, for example only if exceptional"), without naming detention or family,
  so the direct condition is not steered toward the reference answers.
- **Scripts v1.4** (scripts/pipeline_v1_4): score_classifications.py v1.2 (new vocabulary; reads older answers,
  predictions and gold through a documented legacy map and records how many values it mapped);
  run_hybrid_rules.py v1.4 (drop by default; new basis column); build_variant_gold.py (threshold_not_met accepted);
  build_narratives.py (accepts the new outcome words, still accepts the old); selftest_scripts.py: 8 of 8 pass.
- **check_alignment.py v1.0** (new): run after any change. Compares taxonomy, extraction prompt, direct prompt and
  schema, gold and notebook: subtypes, fact statuses, output values, version labels, and attributes (via
  compare_four_way.py). On the new set: 0 errors. On the old set it reports the expected mismatches.

## 5. Not done
- The clingo port has not been re-run for parity with v2.9.
- Compensation completion still has three names (taxonomy completed, gold completion_status, rules compensation_completed): decision pending.
- The GPT-5.4 pilot has not been re-run with prompt v0.12 / v1.2. Old answers can be scored with the v1.2 scorer through the legacy map.
