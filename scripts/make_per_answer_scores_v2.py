#!/usr/bin/env python3
"""
make_per_answer_scores_v2.py (2026-11-29, evening)

v2: adds the Gemini 4 Argon direct runs (commit 7e14933). Otherwise identical to v1;
output files are named _v2.

Builds the per-answer file for statistical analysis: ONE ROW PER MODEL ANSWER
(model x narrative order x replicate), in two tables:
  - hybrid: extraction by the model + our rules (v2.12), scored by score_classifications.py
  - direct: the model makes the assessment itself (prompt v1.2), same scorer

It only MERGES existing outputs; it recomputes no scores:
  classification/<run>_s15/scores_by_answer.csv                       (all 17 in-scope rows)
  classification/<run>_s15/scores_by_answer_excluding_judgment_rows.csv  (12 rows; columns get prefix excl_)
  hybrid/<run>/answers.csv                                            (factors extracted / assessed / dropped)
  runs_api/<run>/<variant>/<model>/part_1_of_1.rep_N.metadata.json    (tokens, time, served model)

Then it checks that the per-order means of the new tables equal the existing
scores_by_model_and_order.csv in every folder, and stops if they do not.

Run from the repository root (conda env 'mitigation'):
  python -I scripts/make_per_answer_scores_v2.py --out-dir analysis/per_answer_v2_2026-11-29
--out-dir must not already exist. Output: per_answer_hybrid_v1.csv,
per_answer_direct_v1.csv, per_answer_scores_v1.xlsx (sheets: hybrid, direct, columns).
"""
import argparse, csv, glob, json, os, sys

# label, family, reasoning setting, classification folder, hybrid folder (hybrid only), run folder
HYBRID = [
    ("GPT-5.4 (none)",    "gpt54",              "GPT",    "none",   "gpt54_hybrid_v0_15_3reps_s15",              "gpt54_v0_15_3reps_v2_12",              "gpt54_extraction_v0_15"),
    ("GPT-5.4 (medium)",  "gpt54med",           "GPT",    "medium", "gpt54med_hybrid_v0_15_3reps_s15",           "gpt54med_v0_15_3reps_v2_12",           "gpt54med_extraction_v0_15"),
    ("GPT-6.2 Sol",       "sol",                "GPT",    "medium", "sol_hybrid_v0_15_3reps_s15",                "sol_v0_15_3reps_v2_12",                "sol_extraction_v0_15"),
    ("GPT-6.2 Astra",     "astra",              "GPT",    "medium", "astra_hybrid_v0_15_3reps_s15",              "astra_v0_15_3reps_v2_12",              "astra_extraction_v0_15"),
    ("Gemini 3.6 Flash",  "gemini",             "Gemini", "medium", "gemini_hybrid_v0_15_3reps_s15",             "gemini_v0_15_3reps_v2_12",             "gemini_extraction_v0_15"),
    ("Gemini 3.8 Flash",  "gemini38med",        "Gemini", "medium", "gemini38med_hybrid_v0_15_3reps_s15",        "gemini38med_v0_15_3reps_v2_12",        "gemini38med_extraction_v0_15"),
    ("Gemini 4 Neon",     "gemini4neonmed",     "Gemini", "medium", "gemini4neonmed_hybrid_v0_15_3reps_s15",     "gemini4neonmed_v0_15_3reps_v2_12",     "gemini4neonmed_extraction_v0_15"),
    ("Gemini 4 Argon",    "gemini4argonmed",    "Gemini", "medium", "gemini4argonmed_hybrid_v0_15_3reps_s15",    "gemini4argonmed_v0_15_3reps_v2_12",    "gemini4argonmed_extraction_v0_15"),
    ("Gemini 4 Hydrogen", "gemini4hydrogenmed", "Gemini", "medium", "gemini4hydrogenmed_hybrid_v0_15_3reps_s15", "gemini4hydrogenmed_v0_15_3reps_v2_12", "gemini4hydrogenmed_extraction_v0_15"),
]
DIRECT = [
    ("GPT-5.4 (none)",   "gpt54",    "GPT", "none",   "gpt54_direct_v1_2_3reps_s15",         None, "gpt54_direct_v1_2"),
    ("GPT-5.4 (medium)", "gpt54med", "GPT", "medium", "gpt54med_direct_v1_2_3reps_s15",      None, "gpt54med_direct_v1_2"),
    ("GPT-6.2 Sol",      "sol",      "GPT", "medium", "sol_direct_v1_2_3reps_s15",           None, "sol_direct_v1_2"),
    # the folder without 'full' holds only 5 answers and is superseded
    ("GPT-6.2 Astra",    "astra",    "GPT", "medium", "astra_direct_v1_2_3reps_full_s15",    None, "astra_direct_v1_2"),
    ("Gemini 4 Argon",   "gemini4argonmed", "Gemini", "medium", "gemini4argonmed_direct_v1_2_3reps_s15", None, "gemini4argonmed_direct_v1_2"),
]
ORDER_RANK = {"C": 0, "N": 1, "D": 2}


def num(s):
    if s is None or s == "":
        return ""
    for cast in (int, float):
        try:
            return cast(s)
        except ValueError:
            pass
    return s


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def tokens(meta):
    u = meta.get("usage") or {}
    if "completion_tokens" in u:   # OpenAI: completion tokens INCLUDE reasoning tokens
        d = u.get("completion_tokens_details") or {}
        return u.get("prompt_tokens"), u.get("completion_tokens"), d.get("reasoning_tokens")
    # Gemini: candidates tokens EXCLUDE thinking tokens; Argon reports no thoughtsTokenCount
    return u.get("promptTokenCount"), u.get("candidatesTokenCount"), u.get("thoughtsTokenCount")


def build(entries, condition):
    rows, checks = [], []
    for label, key, family, setting, cdir, hdir, rdir in entries:
        allr = read_csv(f"classification/{cdir}/scores_by_answer.csv")
        exr = {(r["variant_id"], r["replicate"]): r
               for r in read_csv(f"classification/{cdir}/scores_by_answer_excluding_judgment_rows.csv")}
        ans = {}
        if hdir:
            ans = {(r["variant_id"], r["replicate"]): r for r in read_csv(f"hybrid/{hdir}/answers.csv")}
        if len(allr) != 9 or len(exr) != 9:
            sys.exit(f"STOP: {cdir} has {len(allr)} answers (expected 9)")
        names = list(allr[0].keys())
        metric_cols = names[names.index("in_scope_reference_rows"):]
        for r in allr:
            k = (r["variant_id"], r["replicate"])
            metas = glob.glob(f"runs_api/{rdir}/{r['variant_id']}/*/part_1_of_1.rep_{r['replicate']}.metadata.json")
            if len(metas) != 1:
                sys.exit(f"STOP: expected 1 metadata file for {rdir} {k}, found {len(metas)}")
            m = json.load(open(metas[0], encoding="utf-8"))
            p_tok, o_tok, think = tokens(m)
            out = {"model": label, "model_key": key, "family": family, "reasoning_setting": setting,
                   "served_model": m.get("reported_model"), "condition": condition,
                   "order": r["order"], "variant_id": r["variant_id"], "replicate": int(r["replicate"]),
                   "json_valid": r["json_valid"], "schema_valid": r["schema_valid"], "truncated": r["truncated"],
                   "prompt_tokens": p_tok, "output_tokens": o_tok, "reasoning_tokens": think,
                   "elapsed_s": m.get("elapsed_s"), "finish_reason": m.get("finish_reason")}
            if hdir:
                a = ans[k]
                out.update({"factors_extracted": num(a["factors_in"]), "factors_assessed": num(a["factors_assessed"]),
                            "factors_dropped": num(a["factors_dropped"]), "answer_status": a["status"]})
            for c in metric_cols:
                out[c] = num(r[c])
            for c in metric_cols:
                out["excl_" + c] = num(exr[k][c])
            rows.append(out)
        # check: per-order means of these rows equal the existing per-order file
        for suffix, prefix in (("", ""), ("_excluding_judgment_rows", "excl_")):
            for o in read_csv(f"classification/{cdir}/scores_by_model_and_order{suffix}.csv"):
                sub = [x for x in rows if x["model_key"] == key and x["order"] == o["order"]]
                for col in ("finding_accuracy", "missing_matches", "eligibility_accuracy", "out_of_scope_accuracy"):
                    mine = sum(float(x[prefix + col]) for x in sub) / len(sub)
                    theirs = float(o[col])
                    checks.append((cdir + suffix, o["order"], col, len(sub), mine, theirs, abs(mine - theirs) <= 0.0006))
    rows.sort(key=lambda x: ([e[1] for e in entries].index(x["model_key"]), ORDER_RANK[x["order"]], x["replicate"]))
    return rows, checks


def write_csv(path, rows):
    cols = list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


COLUMNS = [
    ("model", "Model label used in tables"),
    ("model_key", "Folder stem used in the repo (gemini = Gemini 3.6 Flash)"),
    ("family", "GPT or Gemini"),
    ("reasoning_setting", "Requested setting (none or medium). NOT comparable across models: use reasoning_tokens"),
    ("served_model", "Model name the API reported serving"),
    ("condition", "hybrid (model extracts, our rules v2.12 classify) or direct (model assesses, prompt v1.2)"),
    ("order", "Narrative order: C chronological, N non-chronological, D factors distributed. Same case, same 48 gold facts"),
    ("variant_id", "BASE_C / BASE_N / BASE_D"),
    ("replicate", "1-3. Replicates are independent calls; a replicate number links nothing across conditions or models"),
    ("json_valid / schema_valid / truncated", "Answer-level checks (schema_valid is blank for hybrid; see answer_status)"),
    ("prompt_tokens", "Input tokens"),
    ("output_tokens", "OpenAI: completion tokens INCLUDING reasoning. Gemini: candidate tokens EXCLUDING thinking"),
    ("reasoning_tokens", "OpenAI reasoning_tokens; Gemini thoughtsTokenCount. Blank for Gemini 4 Argon (not reported)"),
    ("elapsed_s / finish_reason", "Call duration in seconds; why the model stopped"),
    ("factors_extracted / factors_assessed / factors_dropped", "Hybrid only: fact records returned / assessed by the rules / dropped as schema-invalid"),
    ("answer_status", "Hybrid only: status from hybrid/<run>/answers.csv"),
    ("in_scope_reference_rows", "Gold facts with a reference finding (17 for all rows, 12 with judgment rows set aside)"),
    ("missing_matches", "Gold facts no item in the answer covers, out of ALL 48 (not out of 17). A missed in-scope fact also counts as wrong in finding_accuracy"),
    ("eligibility_accuracy / evidentiary_accuracy / finding_accuracy", "Share of in-scope facts with the reference value. finding_accuracy is the headline measure"),
    ("mitigating_* / not_mitigating_* / macro_f1", "Precision, recall, F1 for the two findings; macro_f1 averages them"),
    ("appropriate_abstention_rate / unjustified_assertion_rate", "On facts whose reference is undetermined: share where the system also says undetermined / asserts a finding"),
    ("reason_jaccard, decision_coverage, selective_accuracy", "As defined in score_classifications.py v1.5"),
    ("out_of_scope_accuracy", "Share of the 31 out-of-scope facts correctly given no mitigation finding"),
    ("duplicate_credit_rate / unmatched_substantive_conclusions", "Matching diagnostics from the scorer"),
    ("excl_<metric>", "Same metric with the five judgment rows (F01, F02, F07, F08, F25) set aside"),
    ("NOTE", "Scores are automatic and not checked by hand. Rules were developed on this same case. The three orders are one case, so the 9 answers per model and condition are not 9 independent cases."),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    if os.path.exists(args.out_dir):
        sys.exit(f"STOP: {args.out_dir} already exists; choose a new name")
    hyb, c1 = build(HYBRID, "hybrid")
    dire, c2 = build(DIRECT, "direct")
    bad = [c for c in c1 + c2 if not c[6]]
    print(f"checks: {len(c1) + len(c2)} compared, {len(bad)} mismatches")
    for c in bad:
        print("MISMATCH", c)
    if bad:
        sys.exit("STOP: per-order means do not match the existing score files; nothing written")
    os.makedirs(args.out_dir)
    write_csv(f"{args.out_dir}/per_answer_hybrid_v2.csv", hyb)
    write_csv(f"{args.out_dir}/per_answer_direct_v2.csv", dire)
    import openpyxl
    wb = openpyxl.Workbook()
    for title, rows in (("hybrid", hyb), ("direct", dire)):
        ws = wb.create_sheet(title) if title != "hybrid" else wb.active
        ws.title = title
        cols = list(rows[0].keys())
        ws.append(cols)
        for r in rows:
            ws.append([("" if r[c] is None else r[c]) for c in cols])
        ws.freeze_panes = "A2"
    ws = wb.create_sheet("columns")
    ws.append(["column(s)", "meaning"])
    for a, b in COLUMNS:
        ws.append([a, b])
    wb.save(f"{args.out_dir}/per_answer_scores_v2.xlsx")
    print(f"hybrid rows {len(hyb)}, direct rows {len(dire)} -> {args.out_dir}")


if __name__ == "__main__":
    main()
