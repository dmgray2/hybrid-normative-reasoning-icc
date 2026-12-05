# Prompt changes, 2026-11-22: extraction v0.11 -> v0.12, direct v1.1 -> v1.2

Extraction v0.12 (one line): victim_empathy no longer offers related_action. Decision 5 (2026-11-22) treats an
action tied to an expression of empathy, such as an offer to pay for damage, as a circumstance of its own
(compensation), so the prompt should not invite the model to fold it into the empathy factor. Made after the
GPT-5.4 pilot; nothing has been run on v0.11.

Direct v1.2 (and schema v1.2):
- mitigation_finding values renamed: mitigating | not_mitigating | undetermined | not_assessed (were established /
  not_established); field not_established_basis renamed not_mitigating_basis.
- New basis value threshold_not_met, defined generally: the circumstance "counts only above a threshold (for example,
  only if exceptional) and the narrative does not describe it as meeting that threshold". No subtype is named, so the
  direct condition is not told which circumstances the reference treats this way.
- conditionally_eligible no longer says "and the narrative does not settle that condition" (a ground below its
  threshold is still conditionally eligible; its finding is not_mitigating).
- Question 3 reads "is this circumstance mitigating in this case?".
Disclosure: changed after the GPT-5.4 pilot, to follow the renamed vocabulary and decision 1/3. The scorer v1.2 maps
answers to v1.0/v1.1 onto the new values, so the pilot answers remain scorable.
