#!/usr/bin/env python3
"""
score_classifications.py  (v1.5, 2026-11-22)

Score legal assessments against the variant gold's REFERENCE values, in the separated model:
legal eligibility, evidentiary status, mitigation finding, not-mitigating basis, and the
reasons for no finding. Weight is never scored, because no system is allowed to give one.

The same scorer serves both conditions of the paper, so they are compared on equal terms:
  * the DIRECT condition: raw answers to direct_assessment_prompt_v1_0.txt (--direct-results);
  * the HYBRID condition, or the rules on gold facts: any table in the common prediction format
    (--predictions-csv), for example the notebook's rule_vs_gold_*.csv (--from-rule-report).

Common prediction format (one row per assessed circumstance)
  response_id, variant_id, model, replicate, row_id, factor_subtype, evidence_quotes (joined by " | "),
  legal_eligibility, evidentiary_status, mitigation_finding,
  not_mitigating_basis (JSON list), no_finding_reasons (JSON list), supports (JSON list of row_ids)
  Blank eligibility = unresolved. Blank finding = not assessed (outside mitigation scope).

v1.5 (2026-11-22)
  --same-reference BASE_N,BASE_D (with the master gold): reuse BASE_C's reference rows for orders that rearrange the
  same sentences without changing any fact. Before reusing them, every gold quotation is checked to occur word for word
  in that order's narrative; the run stops if one does not. (Al Mahdi: all 75 quotations occur in BASE_C, N and D.)

v1.4 (2026-11-22) -- corrections made after looking at the GPT-5.4 pilot; v1.3 stays available for comparison
  * Matching: a prediction of the reference row's own subtype that covers at least 30% of the gold quotation is
    preferred to any other candidate (before: only at 50%, so a longer quotation of another subtype could win; the
    hybrid's empathy prediction lost F24 to its compensation prediction, whose quotation is the longer sentence).
  * One prediction counts once. When one prediction is the best match for several rows (a model merged statements,
    as the extraction prompt asks for one act), it is scored against its PRIMARY row (an in-scope row first, then
    the largest overlap). On every other in-scope row it is still the model's answer and is scored there; on an
    out-of-scope row it is not scored again (column merged_into names the primary row).
  * Duplicate credit = (a) a SEPARATE "mitigating" prediction whose primary row only supports another factor
    (corroboration_only), plus (b) an unmatched "mitigating" prediction whose quotation overlaps a reference row
    that another prediction already credits as mitigating. The old "(n - 1) per multiply-matched prediction" term is
    gone: a merged prediction is one finding, not several.

v1.3 (2026-11-22)
  --judgment-rows FILE (JSON, e.g. judgment_rows_v1.json): reference rows whose value is a judgment call.
  Everything is scored twice: on all rows (the usual files) and with those rows set aside (files ending
  _excluding_judgment_rows). A prediction matched to a set-aside row still counts as matched, so it is
  never turned into an unmatched false positive. reference_rows.csv marks the rows (column judgment_row).

v1.2 (2026-11-22)
  Finding values renamed to the vocabulary of notebook v2.9: mitigating | not_mitigating | undetermined, and the
  basis field not_mitigating_basis (adds threshold_not_met). Older material is read through LEGACY_FINDINGS and
  LEGACY_KEYS (established -> mitigating, not_established -> not_mitigating, not_established_basis ->
  not_mitigating_basis): direct answers to prompt v1.0/v1.1, hybrid predictions from notebook v2.8 or earlier,
  and gold v0.5.18. run_metadata.json records how many values were mapped. Metric names change accordingly
  (mitigating_f1, not_mitigating_f1, mitigating_predictions).

v1.1 (2026-11-16)
  --answers-csv   list every answer, including failed ones (run_hybrid_rules.py writes answers.csv), so
                  an answer that produced no predictions still counts its reference rows as missing.
                  Without it, a --predictions-csv run only sees answers that produced predictions.
  --unmatched     "count" (default): a substantive conclusion about no reference circumstance is a false
                  positive. "ignore": such conclusions are listed but not counted.
  Contamination coding: reference_rows.csv gains variant_status, base_ref_mitigation_finding and
  error_code. On rows that the manipulation changed (variant_status "annotated"), error_code is
  correct / historical (the prediction equals the BASE reference value, which differs from the
  variant's) / other_wrong / missing. Elsewhere it is blank.

How predictions are matched to reference rows
  As in score_extractions.py: by how much of the gold quotation the prediction's quotations cover,
  preferring a row with the gold's own subtype. A reference row with no candidate is "missing".
  Matching is automatic here; doubtful matches are listed (match_quality) for a person to check.

What is computed (per answer, then averaged within each variant before across variants)
  field accuracy     share of in-scope reference rows whose matched prediction has the same value,
                     for eligibility, evidentiary status and finding
  finding metrics    precision, recall and F1 for "mitigating" and "not_mitigating"; macro-F1
                     over the classes with reference support. A missing or undetermined prediction on
                     a substantive reference row is a false negative; a substantive prediction on an
                     undetermined reference row, or on no reference row at all, is a false positive.
  abstention         appropriate abstention = reference undetermined and prediction undetermined, over
                     reference undetermined; unjustified assertion = reference undetermined but
                     prediction substantive
  reasons            mean Jaccard overlap of the reason codes where both say undetermined
  coverage           decision coverage and selective accuracy (scoring specification, section 5)
  duplicate credit   "mitigating" predictions on rows whose reference says corroboration_only, plus
                     second and later "mitigating" predictions on the same reference row, over all
                     "mitigating" predictions
  order agreement    for each model, manipulation and replicate, the share of reference rows whose
                     predicted finding is the same in C, N and D

Usage
  python3 -I score_classifications.py --variant-gold variant_gold_v0_2.xlsx \
      --cases cases_pilot_variant_ids_revised_v0_5_4.xlsx \
      --direct-results runs_api/direct_v1_0_all --schema direct_assessment_schema_v1_0.json \
      --out-dir classification_scores_direct_v1_0
  python3 -I score_classifications.py --variant-gold ... --cases ... \
      --from-rule-report notebooks/outputs/rule_vs_gold_v0_5_18_v2_7.csv --model rules_v2_7 \
      --out-dir classification_scores_rules_on_gold
"""
import argparse
import ast
import collections
import csv
import json
import pathlib
import re
import statistics
import sys

import openpyxl

VERSION = "1.5"
SUBSTANTIVE = ("mitigating", "not_mitigating")
USABLE_STATUSES = {"unchanged", "annotated"}
LLM_NORMALISE = {"unresolved": "", "not_assessed": ""}
SAME_SUBTYPE_MIN = 0.3   # v1.4: a same-subtype prediction covering this share of the gold quotation is preferred
# Vocabulary before notebook v2.9 / direct prompt v1.2 / gold v0.5.19, mapped on reading (counted in LEGACY_COUNT).
LEGACY_FINDINGS = {"established": "mitigating", "not_established": "not_mitigating"}
LEGACY_KEYS = {"not_established_basis": "not_mitigating_basis",
               "ref_not_established_basis": "ref_not_mitigating_basis"}
LEGACY_COUNT = collections.Counter()


def legacy(d, finding_fields=("mitigation_finding",)):
    """Rename old keys and map old finding values in one row (in place); count what was mapped."""
    for old, new in LEGACY_KEYS.items():
        if old in d and new not in d:
            d[new] = d.pop(old)
            LEGACY_COUNT[f"key {old}"] += 1
    for k in finding_fields:
        if d.get(k) in LEGACY_FINDINGS:
            LEGACY_COUNT[f"{k} {d[k]}"] += 1
            d[k] = LEGACY_FINDINGS[d[k]]
    return d


def clean(v):
    return "" if v is None else str(v).strip()


def codes(v):
    if isinstance(v, list):
        return sorted(v)
    text = clean(v)
    if not text:
        return []
    try:
        value = json.loads(text)
    except ValueError:
        value = ast.literal_eval(text) if text.startswith("[") else [text]   # python-style list written by pandas
    return sorted(value)


def spans_in(text, quotes):
    out = []
    for q in quotes:
        q = q.strip()
        if q:
            i = text.find(q)
            if i >= 0:
                out.append((i, i + len(q)))
    return out


def covered(gold_spans, row_spans):
    total = sum(b - a for a, b in gold_spans)
    if not total:
        return 0.0
    hit = 0
    for a, b in gold_spans:
        mask = [False] * (b - a)
        for c, d in row_spans:
            for k in range(max(a, c), min(b, d)):
                mask[k - a] = True
        hit += sum(mask)
    return hit / total


def order_of(variant_id):
    parts = variant_id.split("_")
    return parts[1] if len(parts) > 1 and parts[1] in ("C", "N", "D") else "?"


def manipulation_of(variant_id):
    parts = variant_id.split("_")
    return parts[0] if parts[0] == "BASE" else f"{parts[0]}_{'_'.join(parts[2:])}"


def load_narratives(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)["cases_v2"]
    rows = list(ws.iter_rows(values_only=True))
    head = [clean(h) for h in rows[0]]
    vi, ci, ti = head.index("variant_id"), head.index("anonymous_case_id"), head.index("model_input_text")
    return {r[vi]: (clean(r[ci]), (r[ti] or "").strip()) for r in rows[1:] if r[vi]}


def load_reference(path):
    """Reference rows per variant. From a variant-gold workbook, or (for BASE_C only) the master gold."""
    wb = openpyxl.load_workbook(path, data_only=True)
    sheet = "Variant Gold" if "Variant Gold" in wb.sheetnames else "Master Gold"
    rows = list(wb[sheet].iter_rows(values_only=True))
    head = [clean(h) for h in rows[0]]
    if "ref_mitigation_finding" not in head:
        sys.exit(f"{path} has no reference columns (needs gold v0.5.18 or later)")
    ref = collections.defaultdict(list)
    skipped = collections.Counter()
    for r in rows[1:]:
        d = legacy({h: clean(v) for h, v in zip(head, r)},
                   ("ref_mitigation_finding", "base_ref_mitigation_finding"))
        if not d.get("factor_id") or d.get("narrative_present", "").lower() != "true":
            continue
        if sheet == "Variant Gold" and d.get("variant_status") not in USABLE_STATUSES:
            skipped[d["variant_id"]] += 1
            continue
        d.setdefault("base_factor_id", d["factor_id"])
        ref[d["variant_id"]].append(d)
    return ref, skipped


def strict_loads(text):
    def no_dupes(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"duplicate key {k!r}")
            out[k] = v
        return out
    return json.loads(text, object_pairs_hook=no_dupes)


def load_direct(root, schema_path):
    """Raw direct-condition answers (runner layout) -> common prediction rows + an answer log."""
    validator = None
    if schema_path:
        try:
            import jsonschema
            validator = jsonschema.Draft202012Validator(json.loads(pathlib.Path(schema_path).read_text()))
        except ImportError:
            print("WARNING: jsonschema is not installed; schema validity is not checked.")
    preds, answers = [], []
    for txt in sorted(pathlib.Path(root).rglob("*.txt")):
        if ".failed_" in txt.name:
            continue
        meta_path = next((m for m in (txt.with_suffix(".metadata.json"), txt.with_name(txt.name + ".metadata.json"))
                          if m.exists()), None)
        if meta_path is None:
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        rid = str(txt.relative_to(root)).replace("\\", "/")
        raw = txt.read_text(encoding="utf-8")
        log = {"response_id": rid, "variant_id": meta.get("variant_id"), "model": meta.get("model_name", "unknown"),
               "replicate": meta.get("replicate", 1), "json_valid": False, "repair": "", "schema_valid": None,
               "truncated": meta.get("truncated")}
        try:
            data = strict_loads(raw)
            log["json_valid"] = True
        except ValueError:
            m = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", raw, flags=re.S)
            data = None
            if m:
                try:
                    data = strict_loads(m.group(1))
                    log["repair"] = "stripped_code_fence"
                except ValueError:
                    pass
        if isinstance(data, dict) and validator is not None:
            log["schema_valid"] = not any(True for _ in validator.iter_errors(data))
        answers.append(log)
        if not isinstance(data, dict):
            continue
        for item in data.get("circumstances") or []:
            if not isinstance(item, dict):
                continue
            item = legacy(dict(item))
            preds.append({
                "response_id": rid, "variant_id": log["variant_id"], "model": log["model"],
                "replicate": log["replicate"], "source": "repaired" if log["repair"] else "raw",
                "row_id": clean(item.get("circumstance_id")), "factor_subtype": clean(item.get("factor_subtype")),
                "evidence_quotes": " | ".join(str(q) for q in item.get("evidence_quotes") or []),
                "legal_eligibility": LLM_NORMALISE.get(clean(item.get("legal_eligibility")),
                                                       clean(item.get("legal_eligibility"))),
                "evidentiary_status": clean(item.get("evidentiary_status")),
                "mitigation_finding": LLM_NORMALISE.get(clean(item.get("mitigation_finding")),
                                                        clean(item.get("mitigation_finding"))),
                "not_mitigating_basis": json.dumps(sorted(item.get("not_mitigating_basis") or [])),
                "no_finding_reasons": json.dumps(sorted(item.get("no_finding_reasons") or [])),
                "supports": json.dumps(item.get("supports") or [])})
    return preds, answers


def load_rule_report(path, model):
    """The notebook's rule_vs_gold_*.csv (rules on gold facts) -> common prediction rows."""
    preds = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r = legacy(dict(r))
            preds.append({"response_id": f"{model}/{r['case_id']}", "variant_id": r["case_id"], "model": model,
                          "replicate": 1, "source": "rules", "row_id": r["factor_number"],
                          "factor_subtype": r["factor_subtype"], "evidence_quotes": r.get("evidence_quote", ""),
                          "legal_eligibility": clean(r.get("legal_eligibility")),
                          "evidentiary_status": clean(r.get("evidentiary_status")),
                          "mitigation_finding": clean(r.get("mitigation_finding")),
                          "not_mitigating_basis": json.dumps(codes(r.get("not_mitigating_basis"))),
                          "no_finding_reasons": json.dumps(codes(r.get("no_finding_reasons"))),
                          "supports": "[]"})
    return preds, [{"response_id": f"{model}/{v}", "variant_id": v, "model": model, "replicate": 1,
                    "json_valid": True, "repair": "", "schema_valid": None, "truncated": None}
                   for v in sorted({p["variant_id"] for p in preds})]


def jaccard(a, b):
    a, b = set(a), set(b)
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def ratio(a, b):
    return round(a / b, 4) if b else None


def error_code(g, best):
    """Contamination coding for rows the manipulation changed; blank elsewhere."""
    if g.get("variant_status") != "annotated":
        return ""
    if best is None:
        return "missing"
    ref, base, pred = g["ref_mitigation_finding"], g.get("base_ref_mitigation_finding", ""), best["mitigation_finding"]
    if pred == ref:
        return "correct"
    if base != ref and pred == base:
        return "historical"
    return "other_wrong"


def score_answer(refs, preds, text, count_unmatched=True, skip_ids=frozenset()):
    """Match one answer's predictions to the reference rows of its variant and count everything."""
    pspans = [spans_in(text, p["evidence_quotes"].split(" | ")) for p in preds]
    lines, used = [], collections.Counter()
    for g in refs:
        gspans = spans_in(text, g["narrative_excerpt"].split(" | "))
        cands = []
        for i, p in enumerate(preds):
            ov = covered(gspans, pspans[i])
            if ov > 0:
                cands.append((p["factor_subtype"] == g["factor_subtype"] and ov >= SAME_SUBTYPE_MIN, ov, i))
        cands.sort(reverse=True)
        best = preds[cands[0][2]] if cands else None
        if best is not None:
            used[cands[0][2]] += 1
        quality = "missing" if best is None else ("high" if cands[0][0] and cands[0][1] >= 0.8 else "check")
        lines.append({"base_factor_id": g["base_factor_id"], "factor_subtype": g["factor_subtype"],
                      "match_quality": quality, "matched_row": best["row_id"] if best else "",
                      "_pred_index": cands[0][2] if cands else None, "_overlap": cands[0][1] if cands else 0.0,
                      "_gspans": gspans,
                      "ref_legal_eligibility": g["ref_legal_eligibility"],
                      "ref_evidentiary_status": g["ref_evidentiary_status"],
                      "ref_mitigation_finding": g["ref_mitigation_finding"],
                      "ref_not_mitigating_basis": json.dumps(codes(g["ref_not_mitigating_basis"])),
                      "ref_no_finding_reasons": json.dumps(codes(g["ref_no_finding_reasons"])),
                      "pred_legal_eligibility": best["legal_eligibility"] if best else "",
                      "pred_evidentiary_status": best["evidentiary_status"] if best else "",
                      "pred_mitigation_finding": best["mitigation_finding"] if best else "",
                      "pred_not_mitigating_basis": best["not_mitigating_basis"] if best else "[]",
                      "pred_no_finding_reasons": best["no_finding_reasons"] if best else "[]",
                      "variant_status": g.get("variant_status", ""),
                      "base_ref_mitigation_finding": g.get("base_ref_mitigation_finding", ""),
                      "error_code": error_code(g, best),
                      "judgment_row": g["base_factor_id"] in skip_ids})
    # v1.4: each prediction is scored once, against its primary row.
    primary = {}
    for k, ln in enumerate(lines):
        i = ln["_pred_index"]
        if i is None:
            continue
        rank = (bool(ln["ref_mitigation_finding"]), ln["_overlap"])
        if i not in primary or rank > primary[i][0]:
            primary[i] = (rank, k)
    for k, ln in enumerate(lines):
        i = ln["_pred_index"]
        ln["merged_into"] = ("" if i is None or primary[i][1] == k
                             else lines[primary[i][1]]["base_factor_id"])
    lines_by_id = {ln["base_factor_id"]: ln for ln in lines}
    c = collections.Counter()
    jac = []
    for ln in lines:
        if ln["judgment_row"]:
            continue                      # set aside (its prediction still counts as matched)
        ref_f, pred_f = ln["ref_mitigation_finding"], ln["pred_mitigation_finding"]
        missing = ln["match_quality"] == "missing"
        in_scope = bool(ref_f)
        if in_scope:
            c["in_scope"] += 1
            for field in ("legal_eligibility", "evidentiary_status", "mitigation_finding"):
                c[f"{field}_ok"] += (not missing and ln[f"pred_{field}"] == ln[f"ref_{field}"])
            if ref_f in SUBSTANTIVE:
                c[f"support_{ref_f}"] += 1
                if pred_f == ref_f:
                    c[f"tp_{ref_f}"] += 1
                else:
                    c[f"fn_{ref_f}"] += 1
                    if pred_f in SUBSTANTIVE:
                        c[f"fp_{pred_f}"] += 1
            elif ref_f == "undetermined":
                c["ref_undetermined"] += 1
                if pred_f == "undetermined":
                    c["appropriate_abstention"] += 1
                    jac.append(jaccard(codes(ln["ref_no_finding_reasons"]), codes(ln["pred_no_finding_reasons"])))
                elif pred_f in SUBSTANTIVE:
                    c["unjustified_assertion"] += 1
                    c[f"fp_{pred_f}"] += 1
            if pred_f in SUBSTANTIVE:
                c["substantive_predictions"] += 1
                c["substantive_correct"] += pred_f == ref_f
        else:
            if ln["merged_into"] and lines_by_id[ln["merged_into"]]["ref_mitigation_finding"]:
                continue                  # the same prediction is scored on its in-scope primary row
            c["out_of_scope"] += 1
            c["out_of_scope_ok"] += (not missing and pred_f == "")
            if pred_f == "mitigating" and "corroboration_only" in codes(ln["ref_no_finding_reasons"]):
                c["duplicate_credit"] += 1          # (a) a separate prediction crediting a supporting fact
            elif pred_f in SUBSTANTIVE:
                c[f"fp_{pred_f}"] += 1
    matched_rows = set(i for i in used)
    credited = [ln for ln in lines if ln["pred_mitigation_finding"] == "mitigating" and ln["ref_mitigation_finding"]
                and not ln["judgment_row"]]
    for i, p in enumerate(preds):
        if i not in matched_rows and p["mitigation_finding"] in SUBSTANTIVE:
            if count_unmatched:
                c[f"fp_{p['mitigation_finding']}"] += 1      # a conclusion about no reference circumstance
            c["unmatched_substantive"] += 1
            if p["mitigation_finding"] == "mitigating" and any(covered(ln["_gspans"], pspans[i]) > 0 for ln in credited):
                c["duplicate_credit"] += 1                   # (b) a second credit for an already credited circumstance
    c["mitigating_predictions"] = sum(1 for p in preds if p["mitigation_finding"] == "mitigating")
    f1 = {}
    for cls in SUBSTANTIVE:
        tp, fp, fn = c[f"tp_{cls}"], c[f"fp_{cls}"], c[f"fn_{cls}"]
        f1[cls] = (ratio(tp, tp + fp), ratio(tp, tp + fn), ratio(2 * tp, 2 * tp + fp + fn))
    supported = [cls for cls in SUBSTANTIVE if c[f"support_{cls}"]]
    result = {
        "in_scope_reference_rows": c["in_scope"], "missing_matches": sum(1 for ln in lines if ln["match_quality"] == "missing"),
        "eligibility_accuracy": ratio(c["legal_eligibility_ok"], c["in_scope"]),
        "evidentiary_accuracy": ratio(c["evidentiary_status_ok"], c["in_scope"]),
        "finding_accuracy": ratio(c["mitigation_finding_ok"], c["in_scope"]),
        "mitigating_precision": f1["mitigating"][0], "mitigating_recall": f1["mitigating"][1],
        "mitigating_f1": f1["mitigating"][2],
        "not_mitigating_precision": f1["not_mitigating"][0], "not_mitigating_recall": f1["not_mitigating"][1],
        "not_mitigating_f1": f1["not_mitigating"][2],
        "macro_f1": (round(statistics.mean(f1[cls][2] for cls in supported), 4)
                     if supported and all(f1[cls][2] is not None for cls in supported) else None),
        "appropriate_abstention_rate": ratio(c["appropriate_abstention"], c["ref_undetermined"]),
        "unjustified_assertion_rate": ratio(c["unjustified_assertion"], c["ref_undetermined"]),
        "reason_jaccard": round(statistics.mean(jac), 4) if jac else None,
        "decision_coverage": ratio(c["substantive_predictions"], c["in_scope"]),
        "selective_accuracy": ratio(c["substantive_correct"], c["substantive_predictions"]),
        "out_of_scope_accuracy": ratio(c["out_of_scope_ok"], c["out_of_scope"]),
        "duplicate_credit_rate": ratio(c["duplicate_credit"], c["mitigating_predictions"]),
        "unmatched_substantive_conclusions": c["unmatched_substantive"],
    }
    for ln in lines:
        for k in ("_pred_index", "_overlap", "_gspans"):
            ln.pop(k, None)
    return result, lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant-gold", required=True, help="variant gold workbook (or master gold v0.5.18+ for BASE_C)")
    ap.add_argument("--cases", required=True)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--direct-results", help="folder of raw direct-condition answers")
    src.add_argument("--predictions-csv", help="predictions in the common format")
    src.add_argument("--from-rule-report", help="the notebook's rule_vs_gold_*.csv")
    ap.add_argument("--model", default="rules", help="model name for --from-rule-report")
    ap.add_argument("--schema", default=None, help="direct_assessment_schema_v1_0.json (with --direct-results)")
    ap.add_argument("--answers-csv", default=None,
                    help="with --predictions-csv: every answer, including failed ones (run_hybrid_rules.py answers.csv)")
    ap.add_argument("--unmatched", choices=["count", "ignore"], default="count",
                    help="whether substantive conclusions about no reference circumstance count as false positives")
    ap.add_argument("--same-reference", default=None,
                    help="comma-separated variant IDs that reuse BASE_C's reference rows (unmanipulated orders)")
    ap.add_argument("--judgment-rows", default=None,
                    help="JSON file listing reference rows whose value is a judgment call; scores are also "
                         "written with those rows set aside")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    out = pathlib.Path(args.out_dir)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new name")

    refs, skipped = load_reference(args.variant_gold)
    texts = load_narratives(args.cases)
    same_reference = [v.strip() for v in (args.same_reference or "").split(",") if v.strip()]
    for v in same_reference:
        if "BASE_C" not in refs or v not in texts:
            sys.exit(f"--same-reference {v}: needs BASE_C reference rows and a narrative for {v}")
        absent = [(g["factor_id"], q[:60]) for g in refs["BASE_C"] for q in g["narrative_excerpt"].split(" | ")
                  if q.strip() and q.strip() not in texts[v][1]]
        if absent:
            sys.exit(f"--same-reference {v}: {len(absent)} gold quotation(s) do not occur in its narrative, e.g. {absent[:2]}")
        refs[v] = [dict(g, variant_id=v) for g in refs["BASE_C"]]
    if args.direct_results:
        preds, answers = load_direct(args.direct_results, args.schema)
    elif args.from_rule_report:
        preds, answers = load_rule_report(args.from_rule_report, args.model)
    else:
        with open(args.predictions_csv, encoding="utf-8") as f:
            preds = [legacy(dict(r)) for r in csv.DictReader(f)]
        if args.answers_csv:
            with open(args.answers_csv, encoding="utf-8") as f:
                answers = [{"response_id": a["response_id"], "variant_id": a["variant_id"], "model": a["model"],
                            "replicate": a["replicate"], "json_valid": clean(a.get("json_valid")) == "True",
                            "repair": clean(a.get("repair")), "schema_valid": clean(a.get("schema_valid")) or None,
                            "truncated": clean(a.get("truncated")) or None} for a in csv.DictReader(f)]
        else:
            answers = [{"response_id": r, "variant_id": v, "model": m, "replicate": k, "json_valid": True,
                        "repair": "", "schema_valid": None, "truncated": None}
                       for r, v, m, k in sorted({(p["response_id"], p["variant_id"], p["model"], p["replicate"])
                                                 for p in preds})]
    by_answer = collections.defaultdict(list)
    for p in preds:
        by_answer[p["response_id"]].append(p)

    judgment = {}
    if args.judgment_rows:
        judgment = json.loads(pathlib.Path(args.judgment_rows).read_text(encoding="utf-8"))["rows"]
    row_sets = [("", frozenset())] + ([("_excluding_judgment_rows", frozenset(judgment))] if judgment else [])
    for suffix, skip_ids in row_sets:
        results, all_lines, notes = [], [], []
        for a in answers:
            vid = a["variant_id"]
            if vid not in refs:
                notes.append(f"{a['response_id']}: no usable reference rows for {vid}; not scored")
                continue
            if skipped.get(vid):
                notes.append(f"{vid}: {skipped[vid]} reference row(s) still need annotation and are left out")
            res, lines = score_answer(refs[vid], by_answer.get(a["response_id"], []), texts.get(vid, ("", ""))[1],
                                      count_unmatched=args.unmatched == "count", skip_ids=skip_ids)
            if not a["json_valid"] and not a["repair"]:
                res = {k: (0 if k in ("finding_accuracy", "decision_coverage") else v) for k, v in res.items()}
            row = {"response_id": a["response_id"], "model": a["model"], "variant_id": vid, "order": order_of(vid),
                   "manipulation": manipulation_of(vid), "replicate": a["replicate"], "json_valid": a["json_valid"],
                   "repair": a["repair"], "schema_valid": a["schema_valid"], "truncated": a["truncated"], **res}
            results.append(row)
            for ln in lines:
                all_lines.append({"response_id": a["response_id"], "model": a["model"], "variant_id": vid,
                                  "replicate": a["replicate"], **ln})
        if not results:
            sys.exit("Nothing could be scored: " + "; ".join(notes[:3]))

        # Order agreement: the same manipulation, model and replicate, across C, N and D.
        groups = collections.defaultdict(dict)
        for ln in all_lines:
            key = (ln["model"], manipulation_of(ln["variant_id"]), ln["replicate"], ln["base_factor_id"])
            groups[key][order_of(ln["variant_id"])] = ln["pred_mitigation_finding"]
        agree = collections.defaultdict(list)
        for (model, manip, rep, _fid), by_order in groups.items():
            if len(by_order) >= 2:
                agree[(model, manip, rep)].append(len(set(by_order.values())) == 1)

        out.mkdir(parents=True, exist_ok=True)
        with open(out / f"reference_rows{suffix}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(all_lines[0]))
            w.writeheader()
            w.writerows(all_lines)
        with open(out / f"scores_by_answer{suffix}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(results[0]))
            w.writeheader()
            w.writerows(results)
        metrics = [k for k in results[0] if k not in ("response_id", "model", "variant_id", "order", "manipulation",
                                                     "replicate", "json_valid", "repair", "schema_valid", "truncated")]
        agg = []
        for model, order in sorted({(r["model"], r["order"]) for r in results}):
            sub = [r for r in results if r["model"] == model and r["order"] == order]
            row = {"model": model, "order": order, "variants": len({r["variant_id"] for r in sub}), "answers": len(sub)}
            for m in metrics:
                per_variant = []
                for v in sorted({r["variant_id"] for r in sub}):
                    vals = [r[m] for r in sub if r["variant_id"] == v and r[m] is not None]
                    if vals:
                        per_variant.append(statistics.mean(vals))
                row[m] = round(statistics.mean(per_variant), 4) if per_variant else None
            orders = [statistics.mean(v) for (mm, _manip, _rep), v in agree.items() if mm == model]
            row["order_agreement"] = round(statistics.mean(orders), 4) if orders else None
            agg.append(row)
        with open(out / f"scores_by_model_and_order{suffix}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(agg[0]))
            w.writeheader()
            w.writerows(agg)
        (out / f"scoring_metadata{suffix}.json").write_text(json.dumps({
            "scorer": f"score_classifications.py v{VERSION}", "variant_gold": args.variant_gold,
            "predictions": args.direct_results or args.predictions_csv or args.from_rule_report,
            "unmatched": args.unmatched, "answers_csv": args.answers_csv,
            "legacy_values_mapped": dict(LEGACY_COUNT),
        "same_reference": same_reference,
            "judgment_rows_set_aside": sorted(skip_ids), "judgment_rows_file": args.judgment_rows,
            "notes": notes, "matching": "automatic; check rows with match_quality 'check' or 'missing'",
            "caveat": "Reference values are drafts until ref_status says they were reviewed. "
                      "Within-case variation only: narrative orders and samples are not independent cases."},
            indent=2), encoding="utf-8")
        print(f"Scored {len(results)} answer(s){' with judgment rows set aside' if skip_ids else ''}; wrote {out}/.")
    for n in notes[:5]:
        print("NOTE:", n)


if __name__ == "__main__":
    main()
