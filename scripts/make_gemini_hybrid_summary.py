#!/usr/bin/env python3
"""
make_gemini_hybrid_summary.py (2026-11-28)

Headline HYBRID numbers for the Gemini extraction runs (no direct runs exist yet), in the same
columns as results_summary_2026-11-24.csv where possible. Reads only; means of the per-order scores.
Not a statistical analysis.

Run from the repository root:
  python -I scripts/make_gemini_hybrid_summary.py results_summary_gemini_hybrid_2026-11-28.csv
"""
import csv, glob, json, sys

MODELS = {  # label -> folder stem; requested/served model is read from the metadata files
    "gemini36_medium":       "gemini",
    "gemini38_medium":       "gemini38med",
    "gemini4neon_medium":    "gemini4neonmed",
    "gemini4argon_medium":   "gemini4argonmed",
    "gemini4hydrogen_medium": "gemini4hydrogenmed",
}

def mean(xs):
    xs = [float(x) for x in xs]
    return sum(xs) / len(xs)

def scores(folder, fname):
    return {r["order"]: r for r in csv.DictReader(open(f"classification/{folder}/{fname}", encoding="utf-8"))}

out = []
for label, stem in MODELS.items():
    hs = f"{stem}_hybrid_v0_15_3reps_s15"
    a = scores(hs, "scores_by_model_and_order.csv")
    b = scores(hs, "scores_by_model_and_order_excluding_judgment_rows.csv")
    metas = [json.load(open(f, encoding="utf-8"))
             for f in glob.glob(f"runs_api/{stem}_extraction_v0_15/*/*/part_1_of_1.rep_?.metadata.json")]
    thoughts = [m.get("usage", {}).get("thoughtsTokenCount") for m in metas]
    thoughts = [t for t in thoughts if t is not None]
    answers = list(csv.DictReader(open(f"hybrid/{stem}_v0_15_3reps_v2_12/answers.csv", encoding="utf-8")))
    row = {"model": label,
           "requested_model": ";".join(sorted({m.get("requested_model", "") for m in metas})),
           "served_model": ";".join(sorted({m.get("reported_model", "") for m in metas}))}
    for o in "CDN":
        row[f"hybrid_finding_acc_{o}"] = round(float(a[o]["finding_accuracy"]), 3)
    row["hybrid_finding_acc_mean"] = round(mean([a[o]["finding_accuracy"] for o in "CDN"]), 3)
    row["hybrid_finding_acc_excl_judgment_mean"] = round(mean([b[o]["finding_accuracy"] for o in "CDN"]), 3)
    row["hybrid_macro_f1_mean"] = round(mean([a[o]["macro_f1"] for o in "CDN"]), 3)
    row["hybrid_gold_rows_missed_mean_of_48"] = round(mean([a[o]["missing_matches"] for o in "CDN"]), 1)
    row["hybrid_answers"] = sum(int(a[o]["answers"]) for o in "CDN")
    row["factors_extracted_mean"] = round(mean([r["factors_in"] for r in answers]), 1)
    row["thinking_tokens_extraction_mean"] = round(mean(thoughts)) if thoughts else None
    row["thinking_tokens_n"] = len(thoughts)
    out.append(row)

with open(sys.argv[1], "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)
for r in out:
    print(r)
