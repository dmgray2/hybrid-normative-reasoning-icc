# Prompt changes, extraction v0.14 -> v0.15 (2026-11-22)

Made after the GPT-5.4 run with v0.14 (extraction_scores/gpt54_v0_14), which was scored against all 48 gold facts. The 17
mitigation circumstances were extracted correctly in all three orders; the 31 gravity and culpability facts were either put
in unmapped_facts (order C: 11) or filed under a different subtype from the gold's (order N: 11, order D: 8; typical cases
were intent, organizational role and participation facts filed as other_background_detail or under a neighbouring subtype).

## What changed
1. New section SUBTYPE GUIDE (before RULES): one line for each subtype of conduct_during_offense and offense_gravity, saying
   what it is for. The wording follows the "Use for" column of taxonomy v0.5.5; nothing is added that the taxonomy does not say,
   except the plain examples inside the lines (for instance "reactions to the offense and media coverage").
2. Rule 4 extended: facts about the offense itself, or about the person's part in it, that fit a subtype of
   conduct_during_offense or offense_gravity are factors, not unmapped_facts; other_background_detail only when no other
   subtype fits.

## What did not change
Taxonomy, attribute vocabulary, status values, output format and every other rule are as in v0.14. No legal label, weight or
design target is mentioned. The mitigation subtypes are not described again.

## Caveats for the paper (disclose)
- This is the third revision of the prompt made after looking at output on the same narrative (v0.10 -> v0.12/v0.14 -> v0.15).
  Results on Al Mahdi therefore show that the pipeline can capture this case, not that it generalises.
- Some boundaries in the taxonomy are themselves arguable (participation_degree against organizational_role; intent_degree
  against motive). The guide follows the taxonomy's wording and does not settle them; a score on those rows partly measures
  the gold's choices.

## Linked changes
- Gold v0.5.20 -> v0.5.21: related_action removed from the narrative attributes of F24 (the prompt dropped the key in v0.12;
  no rule reads it). The case-level attributes are unchanged.
- Notebook v2.11 -> v2.12: version labels only (gold 0.5.21, prompt 0.15); no rule changes.
- check_alignment.py v1.1 (audit/alignment_2026-11-22_prompt015_gold0521_b.xlsx): 0 errors, 3 notes.
