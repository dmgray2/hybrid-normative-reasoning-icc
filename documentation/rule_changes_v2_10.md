# Changes of 2026-11-22 (afternoon): notebook v2.10, gold v0.5.20, prompt v0.13, taxonomy v0.5.5, scripts v1.5

Decided by David Gray, 2026-11-22.

## Compensation
- **Decision.** An offer of compensation stays a compensation circumstance (not remorse, not support for empathy). Rule
  145(2)(a)(ii) names conduct after the act, "including any efforts by the person to compensate the victims" (RPE text checked).
  The narrative states only an offer; whether an offer suffices is unresolved, and we do not assume it would have been honoured.
  So: conditionally eligible, evidence satisfied, finding undetermined, reason conditions_unresolved (old label: potentially mitigating).
- **Notebook v2.10.** New rule S3-COMP-01: a compensation factor not stated to be completed is conditionally eligible. Completed
  compensation is unchanged (older S2-COMP-01, mitigating). compensation_completed and offered are now typed true/false
  attributes (a non-boolean raises). False and absent give the same result. Truth table: compensation combinations added, with
  older facts as cell 11 would give them (the older rule says eligible only for completed, established compensation).
- **One attribute.** compensation_completed (true/false) everywhere: completion_status removed from the prompt and the gold;
  the taxonomy's completed renamed compensation_completed.
- **Why the prompt changed (v0.13).** In 3 of GPT-5.4's 7 compensation factors the offer itself was coded fact_status
  not_established, apparently carried over from completion_status = not_established; the rules then read it as an unproven claim
  (not mitigating, burden_not_met). Rule 8 now also says that an offer's status is the status of the offer itself.
- **Gold v0.5.20.** F25: completion_status removed from the narrative attributes (Master Gold and Narrative Gold View; the narrative
  says nothing about payment, and missing information is never coded false); ref_legal_eligibility -> conditionally_eligible; basis note.
- **Taxonomy v0.5.5.** completed -> compensation_completed; coding note on offers; change log; footer.

## Results
- Notebook v2.10 on gold v0.5.20: all cells run, all tests pass. 48/48 factors agree with the reference values in every field.
  Legacy label: 10 of 18 agree; recorded disagreements F01, F02, F08 (unchanged).
- Rows that changed from v2.9: gold F25 only (now conditionally eligible, S3-COMP-01); fixture AHMAD_BASE/7 (the same offer).

## Scoring: judgment-call rows (score_classifications.py v1.3)
- `judgment_rows_v1.json` lists F25, F08, F07, F01, F02 with the reason each is a judgment call. `--judgment-rows` scores every
  answer twice: on all rows, and with those rows set aside (files ending _excluding_judgment_rows). A prediction matched to a
  set-aside row still counts as matched, so it never becomes an unmatched false positive.

## Checks
- check_alignment.py v1.1 adds a gold-structure check (table column names equal header cells; no header outside the table; one
  definedNames element). On the new set: 0 errors. It flags the original v0.5.18 exactly as Excel did.
- **Fix to gold v0.5.19.** The v0.5.19 file written this morning had two definedNames elements (openpyxl adds an empty one next
  to the restored print area), which Excel would also have offered to repair. Corrected in place (cells unchanged); the builders now
  remove the empty element. Please replace any copy of v0.5.19 with the one in this folder.
- Rome Statute Art. 78(1) and RPE Rule 145(1)-(2)(a) as quoted in the direct prompt match the loaded texts word for word.
