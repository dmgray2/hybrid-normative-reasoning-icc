#!/usr/bin/env python3
"""
make_results_summary.py (2026-11-24)

Collect the headline numbers from the classification score folders, the hybrid answers files and the API
response files into one CSV, so every model and condition can be compared in one place. Reads only; computes
means of the per-order scores. Not a statistical analysis: no tests, no confidence intervals.

Run from the repository root:  python -I scripts/make_results_summary.py results_summary_2026-11-24.csv
"""
import csv, glob, json, re, sys

MODELS = {  # label -> (hybrid score dir, direct score dir, extraction runs dir, direct runs dir, hybrid answers csv)
    "gpt54_none":   ("gpt54_hybrid_v0_15_3reps_s15",   "gpt54_direct_v1_2_3reps_s15",       "gpt54_extraction_v0_15",    "gpt54_direct_v1_2",    "gpt54_v0_15_3reps_v2_12"),
    "gpt54_medium": ("gpt54med_hybrid_v0_15_3reps_s15", "gpt54med_direct_v1_2_3reps_s15",   "gpt54med_extraction_v0_15", "gpt54med_direct_v1_2", "gpt54med_v0_15_3reps_v2_12"),
    "sol_medium":   ("sol_hybrid_v0_15_3reps_s15",      "sol_direct_v1_2_3reps_s15",         "sol_extraction_v0_15",      "sol_direct_v1_2",      "sol_v0_15_3reps_v2_12"),
    "astra_medium": ("astra_hybrid_v0_15_3reps_s15",    "astra_direct_v1_2_3reps_full_s15",  "astra_extraction_v0_15",    "astra_direct_v1_2",    "astra_v0_15_3reps_v2_12"),
}

def scores(folder, fname):
    rows = list(csv.DictReader(open(f"classification/{folder}/{fname}", encoding="utf-8")))
    return {r["order"]: r for r in rows}

def mean(xs):
    xs = [float(x) for x in xs]
    return sum(xs) / len(xs)

def tokens(run_dir, key):
    vals = []
    for f in glob.glob(f"runs_api/{run_dir}/*/*/part_1_of_1.rep_?.response.json"):
        m = re.search(rf'"{key}":\s*(\d+)', open(f, encoding="utf-8", errors="replace").read())
        if m:
            vals.append(int(m.group(1)))
    return (round(sum(vals) / len(vals)), len(vals)) if vals else (None, 0)

def factors_mean(hy_dir):
    rows = list(csv.DictReader(open(f"hybrid/{hy_dir}/answers.csv", encoding="utf-8")))
    return round(mean([r["factors_in"] for r in rows]), 1), len(rows)

out = []
for label, (hs, ds, ex, di, hy) in MODELS.items():
    row = {"model": label}
    for cond, folder in (("hybrid", hs), ("direct", ds)):
        a = scores(folder, "scores_by_model_and_order.csv")
        b = scores(folder, "scores_by_model_and_order_excluding_judgment_rows.csv")
        for o in "CDN":
            row[f"{cond}_finding_acc_{o}"] = round(float(a[o]["finding_accuracy"]), 3)
        row[f"{cond}_finding_acc_mean"] = round(mean([a[o]["finding_accuracy"] for o in "CDN"]), 3)
        row[f"{cond}_finding_acc_excl_judgment_mean"] = round(mean([b[o]["finding_accuracy"] for o in "CDN"]), 3)
        row[f"{cond}_macro_f1_mean"] = round(mean([a[o]["macro_f1"] for o in "CDN"]), 3)
        row[f"{cond}_gold_rows_missed_mean_of_48"] = round(mean([a[o]["missing_matches"] for o in "CDN"]), 1)
        row[f"{cond}_answers"] = sum(int(a[o]["answers"]) for o in "CDN")
    row["factors_extracted_mean"], row["extraction_answers"] = factors_mean(hy)
    row["reasoning_tokens_extraction_mean"], _ = tokens(ex, "reasoning_tokens")
    row["reasoning_tokens_direct_mean"], _ = tokens(di, "reasoning_tokens")
    row["completion_tokens_direct_mean"], _ = tokens(di, "completion_tokens")
    out.append(row)

with open(sys.argv[1], "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)
for r in out:
    print({k: r[k] for k in ("model", "hybrid_finding_acc_mean", "hybrid_finding_acc_excl_judgment_mean", "direct_finding_acc_mean",
                             "direct_finding_acc_excl_judgment_mean", "hybrid_gold_rows_missed_mean_of_48", "factors_extracted_mean",
                             "reasoning_tokens_extraction_mean", "reasoning_tokens_direct_mean", "hybrid_answers", "direct_answers")})
print("wrote", sys.argv[1])
