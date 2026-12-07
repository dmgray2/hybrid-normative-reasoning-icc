#!/usr/bin/env python3
"""
validate_extractions.py  (v1.1, 2026-11-16)

Check every raw extraction answer for structural integrity, without repairing it, and collect
the extracted rows into one table for scoring. Replaces scripts/benchmark_extractions.py, which
expected the pre-v0.8 format and a fixed case id.

For each answer (a .txt file with its metadata JSON next to it) the script records:
  json_valid     the raw text parses as one JSON object (duplicate keys and NaN/Infinity rejected)
  schema_valid   the object passes extraction_schema_v0_8.json (needs the jsonschema package)
  case_id_ok     anonymous_case_id equals the variant's id in the cases workbook
  quotes         how many evidence_quotes there are and how many occur verbatim in the narrative
  strict_pass    all of the above, with every quote verbatim
Raw results are never changed. If the raw text fails only because of wrapping (a ```json fence or
text around the JSON object), the script also evaluates a REPAIRED copy, saves it separately, and
reports the repaired results in their own columns, as the scoring specification requires.

v1.1: with --strip-think, a <think>...</think> block before the JSON (printed by some open-weight
reasoning models) is also treated as wrapping. The raw answer is still scored as it is; the repair
is reported in the repaired columns as "stripped_think_block" (plus any other wrapping removed).

Quotes are checked against the whole variant narrative. For split runs (--parts in
format_prompts.py) the prompt asked for quotes from the part only; the narrative-level check is
therefore a little more lenient than the instruction.

Usage
  python3 -I validate_extractions.py --results runs_api/v0_8_all \
      --cases cases_pilot_variant_ids_revised_v0_5_4.xlsx \
      --schema extraction_kit_v0_8/schemas/extraction_schema_v0_8.json \
      --out-dir validation_v0_8_all

Outputs (in --out-dir, which must not exist)
  validation_summary.csv   one line per answer
  extraction_rows.csv      one line per extracted factor or unmapped fact (raw, or repaired if the raw
                           text was unusable and a repair succeeded; the 'source' column says which)
  repaired/                repaired copies, named after the answer
  details.json             every error message
"""
import argparse
import csv
import hashlib
import json
import pathlib
import re
import sys

import openpyxl

VERSION = "1.1"


def sha256_text(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def strict_loads(text):
    def no_dupes(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"duplicate key {k!r}")
            out[k] = v
        return out

    def bad_constant(c):
        raise ValueError(f"invalid JSON constant {c}")
    return json.loads(text, object_pairs_hook=no_dupes, parse_constant=bad_constant)


THINK_RE = re.compile(r"^\s*<think>.*?</think>\s*", flags=re.S)


def try_repair(text, strip_think=False):
    """Return (repaired_text, repair_name) or (None, None). Only removes wrapping; never edits content."""
    if strip_think and THINK_RE.match(text):
        rest = THINK_RE.sub("", text, count=1).strip()
        inner, how = try_repair(rest)
        return (inner, "stripped_think_block+" + how) if inner is not None else (rest, "stripped_think_block")
    t = text.strip()
    m = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", t, flags=re.S)
    if m:
        return m.group(1), "stripped_code_fence"
    start, end = t.find("{"), t.rfind("}")
    if 0 <= start < end and (start > 0 or end < len(t) - 1):
        return t[start:end + 1], "extracted_outer_json_object"
    return None, None


def load_narratives(path, sheet):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)[sheet]
    rows = list(ws.iter_rows(values_only=True))
    head = [str(h).strip() if h else "" for h in rows[0]]
    vi, ci, ti = head.index("variant_id"), head.index("anonymous_case_id"), head.index("model_input_text")
    return {r[vi]: (str(r[ci]), (r[ti] or "").strip()) for r in rows[1:] if r[vi]}


def find_answers(root):
    """Yield (answer_path, metadata_path, metadata) for runner and SaulLM layouts."""
    for txt in sorted(root.rglob("*.txt")):
        if ".failed_" in txt.name:
            continue
        for meta in (txt.with_suffix(".metadata.json"), txt.with_name(txt.name + ".metadata.json")):
            if meta.exists():
                yield txt, meta, json.loads(meta.read_text(encoding="utf-8"))
                break


def check(data, expected_case, narrative, validator):
    errors = []
    schema_ok = None
    if validator is not None:
        errs = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
        schema_ok = not errs
        errors += [f"schema: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message[:200]}" for e in errs[:25]]
    case_ok = isinstance(data, dict) and data.get("anonymous_case_id") == expected_case
    if not case_ok:
        errors.append(f"anonymous_case_id is {data.get('anonymous_case_id')!r}, expected {expected_case!r}"
                      if isinstance(data, dict) else "root is not an object")
    n_q = n_found = 0
    rows = []
    if isinstance(data, dict):
        for kind in ("factors", "unmapped_facts"):
            items = data.get(kind) if isinstance(data.get(kind), list) else []
            for i, it in enumerate(items):
                if not isinstance(it, dict):
                    continue
                quotes = it.get("evidence_quotes") if isinstance(it.get("evidence_quotes"), list) else []
                found = [isinstance(q, str) and q.strip() != "" and q in narrative for q in quotes]
                n_q += len(quotes)
                n_found += sum(found)
                for q, ok in zip(quotes, found):
                    if not ok:
                        errors.append(f"{kind}[{i}]: quote not verbatim: {str(q)[:80]!r}")
                attrs = it.get("factor_attributes_json")
                rows.append({"kind": kind, "row_index": i, "factor_family": it.get("factor_family", ""),
                             "factor_subtype": it.get("factor_subtype", ""), "fact_text": it.get("fact_text", ""),
                             "factor_attributes_json": json.dumps(attrs, ensure_ascii=False, sort_keys=True)
                             if isinstance(attrs, dict) else "",
                             "fact_status": it.get("fact_status", ""),
                             "evidence_quotes": " | ".join(str(q) for q in quotes),
                             "quotes_verbatim": all(found) if quotes else False})
    return {"schema_valid": schema_ok, "case_id_ok": case_ok, "quotes": n_q, "quotes_verbatim": n_found}, errors, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True, help="folder of raw answers (searched recursively)")
    ap.add_argument("--cases", required=True, help="cases workbook holding the narratives")
    ap.add_argument("--cases-sheet", default="cases_v2")
    ap.add_argument("--schema", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--strip-think", action="store_true",
                    help="treat a leading <think>...</think> block as wrapping (reported as a repair)")
    args = ap.parse_args()
    out = pathlib.Path(args.out_dir)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new name")
    try:
        import jsonschema
        validator = jsonschema.Draft202012Validator(json.loads(pathlib.Path(args.schema).read_text(encoding="utf-8")))
    except ImportError:
        validator = None
        print("WARNING: jsonschema is not installed (pip install jsonschema); schema_valid will be blank.")
    narratives = load_narratives(args.cases, args.cases_sheet)
    answers = list(find_answers(pathlib.Path(args.results)))
    if not answers:
        sys.exit("No answers with metadata found under --results")
    out.mkdir(parents=True)
    (out / "repaired").mkdir()

    summary, all_rows, details = [], [], {}
    for txt, meta_path, meta in answers:
        rid = str(txt.relative_to(args.results)).replace("\\", "/")
        variant = meta.get("variant_id")
        model = meta.get("model_name") or pathlib.Path(str(meta.get("model", "unknown"))).name
        if variant not in narratives:
            details[rid] = [f"variant {variant!r} not in the cases workbook; skipped"]
            continue
        expected_case, narrative = narratives[variant]
        raw = txt.read_text(encoding="utf-8")
        line = {"response_id": rid, "variant_id": variant, "model": model, "replicate": meta.get("replicate", 1),
                "part": meta.get("part", 1), "n_parts": meta.get("n_parts", 1),
                "truncated": meta.get("truncated", meta.get("reached_token_budget")),
                "raw_sha256": sha256_text(raw), "json_valid": False, "schema_valid": None, "case_id_ok": False,
                "quotes": 0, "quotes_verbatim": 0, "quote_validity": "", "strict_pass": False, "repair": "",
                "repaired_json_valid": "", "repaired_schema_valid": "", "repaired_strict_pass": "",
                "n_factors": 0, "n_unmapped": 0}
        errors, rows, source = [], [], "raw"
        try:
            data = strict_loads(raw)
            line["json_valid"] = True
        except ValueError as e:
            data = None
            errors.append(f"raw JSON: {e}")
        if data is not None:
            res, errs, rows = check(data, expected_case, narrative, validator)
            line.update(res)
            errors += errs
        else:
            fixed, how = try_repair(raw, args.strip_think)
            if fixed is not None:
                line["repair"] = how
                try:
                    rdata = strict_loads(fixed)
                    line["repaired_json_valid"] = True
                    res, errs, rows = check(rdata, expected_case, narrative, validator)
                    source = "repaired"
                    line["repaired_schema_valid"] = res["schema_valid"]
                    line["repaired_strict_pass"] = bool(res["schema_valid"] is not False and res["case_id_ok"]
                                                        and res["quotes"] and res["quotes"] == res["quotes_verbatim"])
                    line["quotes"], line["quotes_verbatim"] = res["quotes"], res["quotes_verbatim"]
                    errors += [f"(repaired) {e}" for e in errs]
                    (out / "repaired" / (rid.replace("/", "__") + ".repaired.json")).write_text(fixed, encoding="utf-8")
                except ValueError as e:
                    line["repaired_json_valid"] = False
                    errors.append(f"repaired JSON: {e}")
        if line["quotes"]:
            line["quote_validity"] = round(line["quotes_verbatim"] / line["quotes"], 4)
        line["strict_pass"] = bool(line["json_valid"] and line["schema_valid"] is not False and line["case_id_ok"]
                                   and line["quotes"] and line["quotes"] == line["quotes_verbatim"])
        line["n_factors"] = sum(1 for r in rows if r["kind"] == "factors")
        line["n_unmapped"] = sum(1 for r in rows if r["kind"] == "unmapped_facts")
        for r in rows:
            all_rows.append({"response_id": rid, "variant_id": variant, "model": model,
                             "replicate": line["replicate"], "part": line["part"], "source": source, **r})
        summary.append(line)
        details[rid] = errors

    with open(out / "validation_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    fields = ["response_id", "variant_id", "model", "replicate", "part", "source", "kind", "row_index",
              "factor_family", "factor_subtype", "fact_text", "factor_attributes_json", "fact_status",
              "evidence_quotes", "quotes_verbatim"]
    with open(out / "extraction_rows.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(all_rows)
    (out / "details.json").write_text(json.dumps({"validator": f"validate_extractions.py v{VERSION}",
                                                  "schema": args.schema, "errors": details}, indent=2,
                                                 ensure_ascii=False), encoding="utf-8")
    n = len(summary)
    print(f"{n} answer(s): {sum(s['json_valid'] for s in summary)} valid JSON, "
          f"{sum(1 for s in summary if s['schema_valid'])} schema-valid, {sum(s['strict_pass'] for s in summary)} strict pass, "
          f"{sum(1 for s in summary if s['repair'])} needed a wrapping repair. Wrote {out}/")


if __name__ == "__main__":
    main()
