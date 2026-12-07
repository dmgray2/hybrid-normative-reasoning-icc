#!/usr/bin/env python3
"""
make_fact_level_scores_v2.py (2026-11-29, evening)

v2: adds the Gemini 4 Argon direct runs (commit 7e14933). Otherwise identical to v1;
output file is fact_level_v2.csv.

One row per (answer x in-scope gold fact) for fact-level analysis (paired tests, bootstrap over facts,
mixed models with fact as a random effect). In-scope = the 17 gold facts that have a reference finding.
Both conditions are in ONE long file (column 'condition').

It only reshapes classification/<run>_s15/reference_rows.csv. 'correct' = reference finding equals
the system's finding, and a fact the answer never matched (no finding) counts as incorrect, exactly as
score_classifications.py v1.5 does. The script STOPS unless, for every answer, the mean of 'correct'
over the 17 facts equals scores_by_answer.csv finding_accuracy, and the mean over the 12 non-judgment
facts equals scores_by_answer_excluding_judgment_rows.csv finding_accuracy.

Run from the repository root (conda env 'mitigation'):
  python -I scripts/make_fact_level_scores_v2.py --out-dir analysis/fact_level_v2_2026-11-29
--out-dir must not already exist.
"""
import argparse, csv, os, sys

JUDGMENT_FACTS = {"AHMAD_BASE_F01", "AHMAD_BASE_F02", "AHMAD_BASE_F07", "AHMAD_BASE_F08", "AHMAD_BASE_F25"}

# label, key, family, reasoning setting, condition, classification folder
RUNS = [
    ("GPT-5.4 (none)",    "gpt54",              "GPT",    "none",   "hybrid", "gpt54_hybrid_v0_15_3reps_s15"),
    ("GPT-5.4 (medium)",  "gpt54med",           "GPT",    "medium", "hybrid", "gpt54med_hybrid_v0_15_3reps_s15"),
    ("GPT-6.2 Sol",       "sol",                "GPT",    "medium", "hybrid", "sol_hybrid_v0_15_3reps_s15"),
    ("GPT-6.2 Astra",     "astra",              "GPT",    "medium", "hybrid", "astra_hybrid_v0_15_3reps_s15"),
    ("Gemini 3.6 Flash",  "gemini",             "Gemini", "medium", "hybrid", "gemini_hybrid_v0_15_3reps_s15"),
    ("Gemini 3.8 Flash",  "gemini38med",        "Gemini", "medium", "hybrid", "gemini38med_hybrid_v0_15_3reps_s15"),
    ("Gemini 4 Neon",     "gemini4neonmed",     "Gemini", "medium", "hybrid", "gemini4neonmed_hybrid_v0_15_3reps_s15"),
    ("Gemini 4 Argon",    "gemini4argonmed",    "Gemini", "medium", "hybrid", "gemini4argonmed_hybrid_v0_15_3reps_s15"),
    ("Gemini 4 Hydrogen", "gemini4hydrogenmed", "Gemini", "medium", "hybrid", "gemini4hydrogenmed_hybrid_v0_15_3reps_s15"),
    ("GPT-5.4 (none)",    "gpt54",              "GPT",    "none",   "direct", "gpt54_direct_v1_2_3reps_s15"),
    ("GPT-5.4 (medium)",  "gpt54med",           "GPT",    "medium", "direct", "gpt54med_direct_v1_2_3reps_s15"),
    ("GPT-6.2 Sol",       "sol",                "GPT",    "medium", "direct", "sol_direct_v1_2_3reps_s15"),
    ("GPT-6.2 Astra",     "astra",              "GPT",    "medium", "direct", "astra_direct_v1_2_3reps_full_s15"),  # 'full': the other folder has only 5 answers
    ("Gemini 4 Argon",    "gemini4argonmed",    "Gemini", "medium", "direct", "gemini4argonmed_direct_v1_2_3reps_s15"),
]
ORDER = {"BASE_C": "C", "BASE_N": "N", "BASE_D": "D"}


def read_csv(p):
    with open(p, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()
    if os.path.exists(a.out_dir):
        sys.exit(f"STOP: {a.out_dir} already exists; choose a new name")
    out, problems = [], []
    for label, key, family, setting, cond, folder in RUNS:
        ref = [r for r in read_csv(f"classification/{folder}/reference_rows.csv") if r["ref_mitigation_finding"]]
        sa = {(r["variant_id"], r["replicate"]): float(r["finding_accuracy"])
              for r in read_csv(f"classification/{folder}/scores_by_answer.csv")}
        se = {(r["variant_id"], r["replicate"]): float(r["finding_accuracy"])
              for r in read_csv(f"classification/{folder}/scores_by_answer_excluding_judgment_rows.csv")}
        per = {}
        for r in ref:
            k = (r["variant_id"], r["replicate"])
            correct = int(r["ref_mitigation_finding"] == r["pred_mitigation_finding"])
            jr = int(r["base_factor_id"] in JUDGMENT_FACTS)
            per.setdefault(k, []).append((correct, jr))
            out.append({"model": label, "model_key": key, "family": family, "reasoning_setting": setting,
                        "condition": cond, "order": ORDER[r["variant_id"]], "variant_id": r["variant_id"],
                        "replicate": int(r["replicate"]),
                        "answer_id": f"{key}_{cond}_{ORDER[r['variant_id']]}_{r['replicate']}",
                        "fact_id": r["base_factor_id"].replace("AHMAD_BASE_", ""), "factor_subtype": r["factor_subtype"],
                        "judgment_row": jr, "matched": int(bool(r["matched_row"])),
                        "ref_finding": r["ref_mitigation_finding"], "pred_finding": r["pred_mitigation_finding"] or "NONE",
                        "correct": correct,
                        "ref_eligibility": r["ref_legal_eligibility"], "pred_eligibility": r["pred_legal_eligibility"],
                        "ref_evidentiary": r["ref_evidentiary_status"], "pred_evidentiary": r["pred_evidentiary_status"]})
        if len(per) != 9:
            problems.append((folder, "answers", len(per)))
        for k, v in per.items():
            if len(v) != 17:
                problems.append((folder, k, "facts", len(v)))
            allm = sum(c for c, _ in v) / len(v)
            exm_rows = [c for c, j in v if not j]
            exm = sum(exm_rows) / len(exm_rows)
            if abs(allm - sa[k]) > 0.0006 or len(exm_rows) != 12 or abs(exm - se[k]) > 0.0006:
                problems.append((folder, k, "mismatch", round(allm, 4), sa[k], round(exm, 4), se[k], len(exm_rows)))
    print(f"rows {len(out)}, answers {len({r['answer_id'] for r in out})}, problems {len(problems)}")
    for p in problems:
        print("PROBLEM", p)
    if problems:
        sys.exit("STOP: fact-level rows do not reproduce the existing scores; nothing written")
    os.makedirs(a.out_dir)
    with open(f"{a.out_dir}/fact_level_v2.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    print("written", f"{a.out_dir}/fact_level_v2.csv")


if __name__ == "__main__":
    main()
