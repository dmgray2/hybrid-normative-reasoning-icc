#!/usr/bin/env python3
"""
make_gemini_summary.py (2026-11-29; public copy 2026-12-05)

Public copy: the cross-check against results_summary_gemini_hybrid_2026-11-28.csv (the hybrid-only
summary this script replaced) runs only if that file is present; it is not in the public repository.
Nothing else changed.

Headline numbers for the Gemini runs, HYBRID and (where run) DIRECT, in the same columns as
results_summary_2026-11-24.csv where possible. Replaces make_gemini_hybrid_summary.py (2026-11-28),
which is kept unchanged; the hybrid columns here must equal that script's output.
Direct columns are filled only for models with a direct folder (so far Gemini 4 Argon) and left blank
otherwise. Reads only; means of the per-order scores. Not a statistical analysis.

Token columns: Gemini candidatesTokenCount EXCLUDES thinking tokens (unlike OpenAI completion tokens),
so the column is named candidates_tokens_direct_mean, not completion_tokens_direct_mean.
Gemini 4 Argon reports no thoughtsTokenCount, so its thinking-token columns are blank (n = 0).

Run from the repository root:
  python -I scripts/make_gemini_summary.py results_summary_gemini_2026-11-29.csv
"""
import csv, glob, json, os, sys

MODELS = {  # label -> folder stem; requested/served model is read from the metadata files
    "gemini36_medium":        "gemini",
    "gemini38_medium":        "gemini38med",
    "gemini4neon_medium":     "gemini4neonmed",
    "gemini4argon_medium":    "gemini4argonmed",
    "gemini4hydrogen_medium": "gemini4hydrogenmed",
}


def mean(xs):
    xs = [float(x) for x in xs]
    return sum(xs) / len(xs)


def scores(folder, fname):
    return {r["order"]: r for r in csv.DictReader(open(f"classification/{folder}/{fname}", encoding="utf-8"))}


def metas_of(run_dir):
    return [json.load(open(f, encoding="utf-8"))
            for f in sorted(glob.glob(f"runs_api/{run_dir}/*/*/part_1_of_1.rep_?.metadata.json"))]


def usage_vals(metas, key):
    v = [m.get("usage", {}).get(key) for m in metas]
    return [x for x in v if x is not None]


if len(sys.argv) != 2:
    sys.exit("usage: python -I scripts/make_gemini_summary.py <output.csv>")
if os.path.exists(sys.argv[1]):
    sys.exit(f"STOP: {sys.argv[1]} already exists; choose a new name")

out = []
for label, stem in MODELS.items():
    # ---- hybrid (same code as make_gemini_hybrid_summary.py) ----
    hs = f"{stem}_hybrid_v0_15_3reps_s15"
    a = scores(hs, "scores_by_model_and_order.csv")
    b = scores(hs, "scores_by_model_and_order_excluding_judgment_rows.csv")
    metas = metas_of(f"{stem}_extraction_v0_15")
    thoughts = usage_vals(metas, "thoughtsTokenCount")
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

    # ---- direct (only where a scored direct folder exists) ----
    ds = f"{stem}_direct_v1_2_3reps_s15"
    have_direct = os.path.isdir(f"classification/{ds}")
    if have_direct:
        c = scores(ds, "scores_by_model_and_order.csv")
        d = scores(ds, "scores_by_model_and_order_excluding_judgment_rows.csv")
        dmetas = metas_of(f"{stem}_direct_v1_2")
        dthoughts = usage_vals(dmetas, "thoughtsTokenCount")
        dcand = usage_vals(dmetas, "candidatesTokenCount")
        n_ans = sum(int(c[o]["answers"]) for o in "CDN")
        if n_ans != 9 or len(dmetas) != 9:
            sys.exit(f"STOP: {ds} has {n_ans} scored answers and {len(dmetas)} metadata files (expected 9 and 9)")
    for o in "CDN":
        row[f"direct_finding_acc_{o}"] = round(float(c[o]["finding_accuracy"]), 3) if have_direct else None
    row["direct_finding_acc_mean"] = round(mean([c[o]["finding_accuracy"] for o in "CDN"]), 3) if have_direct else None
    row["direct_finding_acc_excl_judgment_mean"] = round(mean([d[o]["finding_accuracy"] for o in "CDN"]), 3) if have_direct else None
    row["direct_macro_f1_mean"] = round(mean([c[o]["macro_f1"] for o in "CDN"]), 3) if have_direct else None
    row["direct_gold_rows_missed_mean_of_48"] = round(mean([c[o]["missing_matches"] for o in "CDN"]), 1) if have_direct else None
    row["direct_answers"] = n_ans if have_direct else 0
    row["thinking_tokens_direct_mean"] = round(mean(dthoughts)) if have_direct and dthoughts else None
    row["thinking_tokens_direct_n"] = len(dthoughts) if have_direct else 0
    row["candidates_tokens_direct_mean"] = round(mean(dcand)) if have_direct and dcand else None
    out.append(row)

# ---- check: hybrid columns reproduce the 2026-11-28 file ----
old_path = "results_summary_gemini_hybrid_2026-11-28.csv"
old = ({r["model"]: r for r in csv.DictReader(open(old_path, encoding="utf-8"))}
       if os.path.exists(old_path) else None)
if old is None:
    print(f"{old_path} not present: cross-check skipped")
    old = {r["model"]: {} for r in out}
bad = []
for r in out:
    for k, v in old[r["model"]].items():
        mine = "" if r[k] is None else str(r[k])
        if mine != v:
            bad.append((r["model"], k, mine, v))
print(f"check against {old_path}: {len(out)} models, {len(bad)} mismatches")
for x in bad:
    print("MISMATCH", x)
if bad:
    sys.exit("STOP: hybrid columns do not reproduce the 2026-11-28 summary; nothing written")

with open(sys.argv[1], "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)
print("written", sys.argv[1])
for r in out:
    print(r)
