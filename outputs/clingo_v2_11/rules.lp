% ICC mitigation: logic-ready rules (generated from LOGIC_RULES).
empathy_expression(empathy;sympathy;compassion;regret_and_empathy).
discretionary_ground(age;education;socioeconomic_circumstances;community_assistance;good_character).
mitigation_ground(admission_of_guilt;age;childhood_victimization;community_assistance;compensation;cooperation;criminal_history;damage_limitation;detention_conduct;diminished_capacity;duress;education;family_circumstances;good_character;health;initial_opposition;necessity_claim;peacebuilding_or_reconciliation;rehabilitation_or_reintegration_prospects;remorse;responsibility_acceptance;role_preparedness;socioeconomic_circumstances;trauma_history;victim_assistance;victim_empathy).
ruled_subtype(admission_of_guilt;age;community_assistance;compensation;cooperation;criminal_history;damage_limitation;detention_conduct;education;family_circumstances;good_character;initial_opposition;organizational_role;rehabilitation_or_reintegration_prospects;remorse;socioeconomic_circumstances;victim_assistance;victim_empathy).
threshold_subtype(detention_conduct;family_circumstances).
separate_role_subtype(motive).
% established: Project convention: stipulated and established both count as proven.
established(S,F) :- status(S,F,established).
established(S,F) :- status(S,F,stipulated).
% established_subtype: Scenario-level fact, derived in this one place (C2).
established_subtype(S,Sub) :- subtype(S,F,Sub), established(S,F).
% burden_failed: Al Mahdi ¶74 (balance of probabilities), ¶92 (unsupported argument rejected); Katanga ¶34 (the Defence establishes); Lubanga ¶34.
% "not established" = not derived; "-true_attr" = the record says false.
burden_failed(S,F) :- factor(S,F), not established(S,F), -true_attr(S,F,supporting_evidence).
% empathy_contested: Al Mahdi ¶104 (the victims' representative's challenge was REJECTED there; only an ESTABLISHED challenge counts).
empathy_contested(S) :- subtype(S,G,victim_empathy), established(S,G), attr(S,G,claim,contested_victim_empathy).
% challenge: Decision 7 (2026-11-22): a party's claim that the person showed no empathy is a challenge, not a circumstance of the person. It can still undercut S3-EMP-01 when established.
challenge(S,F) :- attr(S,F,claim,contested_victim_empathy).
% threshold_unmet: Decisions 1 and 3 (2026-11-22): Ntaganda para. 229; Bemba paras. 78-79; Al Hassan fn. 249. Only conduct or circumstances the narrative calls exceptional can count.
threshold_unmet(S,F) :- subtype(S,F,Sub), threshold_subtype(Sub), not true_attr(S,F,exceptional).
% basis_unsupported: Al Mahdi ¶97: the prognosis was accepted because of the admission and cooperation.
basis_unsupported(S,F) :- attr(S,F,basis,B), not established_subtype(S,B).
% s3_resp_01: Al Mahdi paras. 98-100: the early acknowledgment of responsibility and the detailed account are part of the admission-of-guilt finding, not a separate circumstance.
corroborates(S,F) :- subtype(S,F,responsibility_acceptance), established_subtype(S,admission_of_guilt).
% s3_coop_06: Decision 6 (2026-11-22): statements about the same cooperation are one circumstance (the extraction prompt's unit rule). A further cooperation factor with no rule of its own supports the established one and is not counted again (Al Mahdi gold F36 with F22).
has_old(S,F) :- old_elig(S,F,_).
counted_coop(S,G) :- subtype(S,G,cooperation), established(S,G), old_elig(S,G,eligible).
corroborates(S,F) :- subtype(S,F,cooperation), not has_old(S,F), counted_coop(S,G), F != G.
% basis_supported: Al Mahdi ¶97 (see basis_unsupported). Subtype-level link: see the v2.6 change log.
basis_supported(S,F) :- subtype(S,F,rehabilitation_or_reintegration_prospects), attr(S,F,basis,_), not basis_unsupported(S,F).
% s3_emp_01: Al Mahdi ¶¶104–105 (empathy noted "in addition to" remorse); Katanga ¶117 (compassion may be taken into account, with less weight than remorse).
reason(S,F,s3_emp_01,eligible) :- subtype(S,F,victim_empathy), not challenge(S,F), attr(S,F,expression,E), empathy_expression(E).
% s3_org_01: Al Mahdi ¶90: committing the crime as part of an organised group "does not constitute a mitigating circumstance".
reason(S,F,s3_org_01,excluded) :- subtype(S,F,organizational_role), attr(S,F,claim,acted_within_organized_group).
% s3_reint_01: Al Mahdi ¶97: the Chamber accepts that the admission and cooperation show likely reintegration, and accords limited weight.
reason(S,F,s3_reint_01,conditionally_eligible) :- subtype(S,F,rehabilitation_or_reintegration_prospects), attr(S,F,prognosis,likely_successful_reintegration), basis_supported(S,F).
% s3_disc_01: Rule 145(1)(c) (age, education, social and economic condition: considerations that can cut either way); Al Mahdi ¶¶95–96 (given no weight there); Al Hassan ¶¶115–116 (good character).
reason(S,F,s3_disc_01,conditionally_eligible) :- subtype(S,F,Sub), discretionary_ground(Sub).
% s3_prior_01: Al Mahdi ¶96: absence of prior convictions is common among those convicted by international tribunals and "shall not ... be counted as a relevant mitigating circumstance".
reason(S,F,s3_prior_01,excluded) :- subtype(S,F,criminal_history), -true_attr(S,F,prior_convictions).
% s3_fam_01: Bemba ¶78 and fn. 243 (family circumstances get little if any weight "unless exceptional"); Al Hassan ¶87.
reason(S,F,s3_fam_01,conditionally_eligible) :- subtype(S,F,family_circumstances), true_attr(S,F,exceptional).
% s3_fam_02: Bemba ¶78; Al Hassan ¶87; decision 3 (2026-11-22): family circumstances count only when exceptional. In scope, so not excluded; short of the threshold, so not mitigating.
reason(S,F,s3_fam_02,conditionally_eligible) :- subtype(S,F,family_circumstances), threshold_unmet(S,F).
% s3_comp_01: Rule 145(2)(a)(ii) (conduct after the act, "including any efforts by the person to compensate the victims"); Al Mahdi para. 104 (the offer to reimburse the door cited as an action showing empathy). Decision of 2026-11-22: an offer not stated to be carried out is an effort whose sufficiency is unresolved. Completed compensation is S2-COMP-01 (older cell).
reason(S,F,s3_comp_01,conditionally_eligible) :- subtype(S,F,compensation), not true_attr(S,F,compensation_completed).
% s3_opp_01: Al Mahdi ¶89 (initial reluctance "of some relevance", weight attached, "despite accepting the decision ... and his full implication"), ¶93 ("do constitute mitigating circumstances"); Al Hassan ¶115 (initial reluctance "can amount to" a mitigating circumstance).
reason(S,F,s3_opp_01,eligible) :- subtype(S,F,initial_opposition).
% s3_det_01: Ntaganda para. 229 (good behaviour is expected and not credited "unless exceptional"), para. 235 (specific commendable conduct in detention weighed); Al Hassan fn. 249 ("exemplary behaviour in detention" in Al Mahdi).
reason(S,F,s3_det_01,eligible) :- subtype(S,F,detention_conduct), true_attr(S,F,exceptional).
% s3_det_02: Decision 1 (2026-11-22): Ntaganda para. 229; Bemba para. 79 (exemplary versus irreproachable); Al Hassan fn. 249. Conduct expected of any detainee is in scope but not mitigating.
reason(S,F,s3_det_02,conditionally_eligible) :- subtype(S,F,detention_conduct), threshold_unmet(S,F).
% older_rules: The older rule cells (not yet migrated). Their result enters as a fact, so the one conflict policy below also covers them.
reason(S,F,older_rules,E) :- old_elig(S,F,E).
% out_s3_emp_01: Al Mahdi ¶104 (see empathy_contested).
out(S,F,s3_emp_01) :- subtype(S,F,victim_empathy), empathy_contested(S).
% note_remorse_ground: Al Mahdi ¶103: the remorse was for the damage caused to family, community, country and the international community.
note(S,F,remorse_grounded_in_harm_to_others) :- subtype(S,F,remorse), established(S,F), true_attr(S,F,victim_focused_explanation).
% triggered: Horty, Reasons as Defaults, ch. 1 and ch. 5 (exclusion).
triggered(S,F,R,E) :- reason(S,F,R,E), not out(S,F,R).
% evid: Al Mahdi ¶74 (the Defence establishes mitigating circumstances on a balance of probabilities), ¶92. The narrative's fact_status stands in for the fact-finder: not_satisfied needs a status of not_established or a claim shown to be unsupported.
open_status(S,F) :- status(S,F,alleged).
open_status(S,F) :- status(S,F,disputed).
open_status(S,F) :- status(S,F,unknown).
evid(S,F,satisfied) :- established(S,F).
evid(S,F,not_satisfied) :- burden_failed(S,F).
evid(S,F,not_satisfied) :- status(S,F,not_established).
evid(S,F,satisfied) :- basis_supported(S,F), open_status(S,F), not burden_failed(S,F).
evid(S,F,disputed) :- status(S,F,disputed), not burden_failed(S,F), not basis_supported(S,F).
evid(S,F,unknown) :- status(S,F,alleged), not burden_failed(S,F), not basis_supported(S,F).
evid(S,F,unknown) :- status(S,F,unknown), not burden_failed(S,F), not basis_supported(S,F).
% contested: Global skeptical policy (C4).
contested(S,F) :- triggered(S,F,_,E1), triggered(S,F,_,E2), E1 != E2.
% in_scope: Project convention: a mitigation finding is made for grounds of mitigation, and for any other factor an eligibility rule speaks to.
in_scope(S,F) :- subtype(S,F,Sub), mitigation_ground(Sub), not corroborates(S,F), not challenge(S,F).
in_scope(S,F) :- triggered(S,F,_,_), not challenge(S,F).
% note_emp: Katanga ¶117.
note(S,F,weight_less_than_remorse) :- triggered(S,F,s3_emp_01,_).
% note_disc: Al Mahdi ¶74 (considerable discretion as to what mitigates and its weight).
note(S,F,weight_at_chamber_discretion) :- triggered(S,F,s3_disc_01,_).
% eligibility: Global skeptical policy (C4).
eligibility(S,F,E) :- triggered(S,F,_,E), not contested(S,F).
% settled: Al Mahdi ¶74 (burden); the eligibility rules above; decisions 1 and 3 (threshold).
settled(S,F,mitigating) :- eligibility(S,F,eligible), evid(S,F,satisfied).
settled(S,F,not_mitigating) :- eligibility(S,F,excluded).
settled(S,F,not_mitigating) :- in_scope(S,F), evid(S,F,not_satisfied).
settled(S,F,not_mitigating) :- threshold_unmet(S,F), eligibility(S,F,conditionally_eligible).
% ne_basis: Keeps the grounds of "not mitigating" apart (law, evidence, threshold).
ne_basis(S,F,legally_excluded) :- eligibility(S,F,excluded).
ne_basis(S,F,burden_not_met) :- in_scope(S,F), evid(S,F,not_satisfied).
ne_basis(S,F,threshold_not_met) :- threshold_unmet(S,F), eligibility(S,F,conditionally_eligible).
% finding: Failure to derive a finding is reported as undetermined, never as a negative finding.
is_settled(S,F) :- settled(S,F,_).
finding(S,F,V) :- settled(S,F,V).
finding(S,F,undetermined) :- in_scope(S,F), not is_settled(S,F).
% nf_reason: Project diagnostics. Several reasons may hold at once; all are reported.
open(S,F) :- finding(S,F,undetermined).
has_elig(S,F) :- eligibility(S,F,_).
nf_reason(S,F,encoded_rule_conflict) :- open(S,F), contested(S,F).
nf_reason(S,F,conditions_unresolved) :- open(S,F), eligibility(S,F,conditionally_eligible).
nf_reason(S,F,conditions_unresolved) :- open(S,F), not has_elig(S,F), not contested(S,F), subtype(S,F,Sub), ruled_subtype(Sub).
nf_reason(S,F,rule_not_implemented) :- open(S,F), not has_elig(S,F), not contested(S,F), subtype(S,F,Sub), not ruled_subtype(Sub).
nf_reason(S,F,evidence_insufficient) :- open(S,F), evid(S,F,unknown).
nf_reason(S,F,evidence_insufficient) :- open(S,F), evid(S,F,disputed).
nf_reason(S,F,legal_underdetermination) :- open(S,F), subtype(S,F,Sub), legal_dispute(Sub).
nf_reason(S,F,corroboration_only) :- open(S,F), old_role(S,F,corroboration), not has_elig(S,F).
other_role(S,F) :- old_role(S,F,gravity).
other_role(S,F) :- old_role(S,F,culpability).
other_role(S,F) :- subtype(S,F,Sub), separate_role_subtype(Sub).
oos(S,F) :- factor(S,F), not in_scope(S,F).
nf_reason(S,F,outside_mitigation_scope) :- oos(S,F), challenge(S,F).
nf_reason(S,F,separate_sentencing_role) :- oos(S,F), not challenge(S,F), other_role(S,F).
nf_reason(S,F,evidence_insufficient) :- oos(S,F), not challenge(S,F), other_role(S,F), evid(S,F,unknown).
nf_reason(S,F,evidence_insufficient) :- oos(S,F), not challenge(S,F), other_role(S,F), evid(S,F,disputed).
nf_reason(S,F,corroboration_only) :- oos(S,F), not challenge(S,F), not other_role(S,F), old_role(S,F,corroboration).
nf_reason(S,F,corroboration_only) :- oos(S,F), not challenge(S,F), not other_role(S,F), corroborates(S,F).
nf_reason(S,F,outside_mitigation_scope) :- oos(S,F), not challenge(S,F), not other_role(S,F), not old_role(S,F,corroboration), not corroborates(S,F).
% weight: Rule 145(1)(b) (the Court balances the factors); Al Mahdi ¶74. Weight is never computed.
weight(S,F,judicial_discretion) :- finding(S,F,mitigating).
