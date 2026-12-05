#!/usr/bin/env python3
"""
run_hybrid_rules.py  (v1.4, 2026-11-22)

The HYBRID condition: run the notebook's rule layer on each model's extraction answers, and write
the results in the common prediction format that score_classifications.py reads.

Initially drafted with Claude (Anthropic). Read it before relying on it.

v1.4 (2026-11-22)
  * --invalid-factors drop is now the default (decision 19); strict stays available for the comparison.
  * Output column not_mitigating_basis (notebook v2.9 vocabulary); a v2.8 notebook's not_established_basis
    is still read. Finding values are whatever the notebook reports (mitigating | not_mitigating | undetermined
    for v2.9).

v1.3 (2026-11-20)
  * --invalid-factors drop now also catches errors raised by the RULES themselves (for example an
    attribute value outside the rule's vocabulary, such as timing = "pre_trial"), not only the
    notebook validator's errors. In v1.0-v1.2 such an error failed the whole answer even under drop.
    If the whole-answer run raises, each factor is run alone; a factor whose single-factor run raises
    is dropped (listed in answers.csv as "rule-time factor N: ...") and the rules run again on the
    rest. If the rest still raises (an interaction between factors), the answer fails, as before.
  * --aliases FILE (off by default): read a small JSON table of exact-match value substitutions for
    attribute values, applied to the extracted answer BEFORE validation and the rules, identically
    for every model. Every substitution is written to normalizations.csv and counted in answers.csv
    (column "normalized"); the raw answer files are never changed; the table's SHA-256 is recorded in
    run_metadata.json. See aliases_v1_3.json for the format. Declare the table before a clean run and
    report results with and without it.

How it uses the rules
  The rules are NOT copied into this script. It loads the code cells of the rule notebook you name
  (by default mitigation_pipeline_2_7_gold_v0_5_18.ipynb), from the first code cell up to and
  including cell 12 (the LLM JSON validator and adapter), and calls that cell's
  run_pilot_extraction_json() on every answer. So the hybrid always uses exactly the rules in the
  notebook, and a rule change means pointing this script at the new notebook. The notebook's own
  tests in those cells run once at start-up; if one fails, this script stops.
  The notebook must be run from inside the repository (it looks for the gold there), so this
  script changes into the notebook's folder while it loads.

Input
  A folder of raw extraction answers in the layout run_api_extraction.py writes
  (<variant>/<model>/part_K_of_N.rep_R.txt with .metadata.json next to each). The SaulLM layout
  that validate_extractions.py accepts also works. Answers split into parts (format_prompts.py
  --parts) are joined before the rules run: the factor lists and unmapped lists of all parts of one
  variant, model and replicate are concatenated. A group with a missing or failed part is
  reported and not run.

  Raw text is used as is. If it is not JSON only because of wrapping (a ```json fence or text around
  the object), the wrapping is removed, exactly as in validate_extractions.py, and the answer is
  marked "repaired". With --strip-think, a <think>...</think> block before the JSON is also removed
  (open-weight reasoning models); the answer is marked "repaired_think". Content is never edited.

Two policies you choose (both recorded in run_metadata.json)
  --invalid-factors strict   the notebook's own behaviour: if any factor fails validation
                             (for example a quotation not found verbatim in the narrative), the
                             whole answer fails and the hybrid makes no assessment for it.
  --invalid-factors drop     (default since v1.4, decision 19) each factor is validated on its own by the notebook's validator; the
                             ones that fail are dropped and listed, and the rules run on the rest.
  Unmatched extractions (items that match no gold factor) are always classified and written out;
  score_classifications.py decides how to count them (its --unmatched option).

Usage (from the repository folder, conda env "mitigation" active)
  python3 -I scripts/pipeline_v1_2/run_hybrid_rules.py \
      --notebook notebooks/mitigation_pipeline_2_7_gold_v0_5_18.ipynb \
      --results runs_api/v0_9_all \
      --cases cases_pilot_variant_ids_revised_v0_5_4.xlsx \
      --out-dir hybrid_v2_7_on_v0_9_all
  then
  python3 -I scripts/pipeline_v1_2/score_classifications.py --variant-gold <variant gold> \
      --cases <same cases> --predictions-csv hybrid_v2_7_on_v0_9_all/predictions.csv \
      --answers-csv hybrid_v2_7_on_v0_9_all/answers.csv --out-dir classification_scores_hybrid

Outputs (in --out-dir, which must not exist)
  predictions.csv     one row per assessed circumstance, in the common prediction format
  answers.csv         one row per answer group: status (ok / failed / incomplete_parts), source
                      (raw / repaired / repaired_think), factor counts, dropped factors, the error
  rule_reports.jsonl  the notebook's full report for every answer, for checking by hand
  run_metadata.json   versions, SHA-256 of the notebook, options, counts, notebook start-up output
"""
import argparse
import collections
import contextlib
import csv
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import sys

import openpyxl

VERSION = "1.4"
LAST_CELL_MARKER = "12 — STRICT LLM JSON VALIDATOR"
PART_RE = re.compile(r"part_(\d+)_of_(\d+)")


def clean(v):
    return "" if v is None else str(v).strip()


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


def parse_answer(raw, strip_think):
    """Return (data, source) or (None, error). Only wrapping is removed, never content."""
    try:
        return strict_loads(raw), "raw"
    except ValueError:
        pass
    text, tag = raw, "repaired"
    if strip_think and THINK_RE.match(raw):
        text, tag = THINK_RE.sub("", raw, count=1), "repaired_think"
        try:
            return strict_loads(text), tag
        except ValueError:
            pass
    t = text.strip()
    m = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", t, flags=re.S)
    candidate = m.group(1) if m else None
    if candidate is None:
        start, end = t.find("{"), t.rfind("}")
        if 0 <= start < end:
            candidate = t[start:end + 1]
    if candidate is not None:
        try:
            return strict_loads(candidate), tag
        except ValueError as e:
            return None, f"not valid JSON after removing wrapping: {e}"
    return None, "not valid JSON"


def load_notebook(path):
    """Execute the notebook's code cells up to cell 12 and return its namespace and start-up output."""
    nb = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    cells = [''.join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    last = [i for i, s in enumerate(cells) if LAST_CELL_MARKER in s]
    if len(last) != 1:
        sys.exit(f"Could not find exactly one cell containing {LAST_CELL_MARKER!r} in {path}")
    ns = {"__name__": "rule_notebook", "display": lambda *a, **k: None}
    buf = io.StringIO()
    here = os.getcwd()
    os.chdir(pathlib.Path(path).resolve().parent)
    try:
        with contextlib.redirect_stdout(buf):
            for i, src in enumerate(cells[:last[0] + 1]):
                if src.lstrip().startswith(("%", "!")):
                    continue
                try:
                    exec(compile(src, f"{path}#code{i}", "exec"), ns)
                except Exception as e:
                    print(buf.getvalue()[-3000:], file=sys.stderr)
                    sys.exit(f"The notebook failed while loading (code cell {i}): {type(e).__name__}: {e}")
    finally:
        os.chdir(here)
    for name in ("run_pilot_extraction_json", "validate_model_json"):
        if name not in ns:
            sys.exit(f"The notebook does not define {name}()")
    return ns, buf.getvalue()


def load_narratives(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)["cases_v2"]
    rows = list(ws.iter_rows(values_only=True))
    head = [clean(h) for h in rows[0]]
    vi, ci, ti = head.index("variant_id"), head.index("anonymous_case_id"), head.index("model_input_text")
    return {r[vi]: (clean(r[ci]), (r[ti] or "").strip()) for r in rows[1:] if r[vi]}


def find_answers(root):
    """Yield (txt_path, metadata) for every answer that has metadata."""
    for txt in sorted(root.rglob("*.txt")):
        if ".failed_" in txt.name:
            continue
        for meta in (txt.with_suffix(".metadata.json"), txt.with_name(txt.name + ".metadata.json")):
            if meta.exists():
                yield txt, json.loads(meta.read_text(encoding="utf-8"))
                break


def group_key(txt, meta, root):
    m = PART_RE.search(txt.name)
    part, n_parts = (int(m.group(1)), int(m.group(2))) if m else (meta.get("part", 1), meta.get("n_parts", 1))
    variant = meta.get("variant_id") or txt.parent.parent.name
    model = meta.get("model_name") or meta.get("model") or txt.parent.name
    rep = meta.get("replicate", 1)
    return (variant, model, rep), int(part), int(n_parts)


def report_to_rows(report, response_id, variant, model, rep):
    rows = []
    for r in report["factors"]:
        rows.append({
            "response_id": response_id, "variant_id": variant, "model": model, "replicate": rep,
            "row_id": clean(r.get("factor_number")), "factor_subtype": clean(r.get("factor_subtype")),
            "evidence_quotes": clean(r.get("evidence_quote")),
            "legal_eligibility": clean(r.get("legal_eligibility")),
            "evidentiary_status": clean(r.get("evidentiary_status")),
            "mitigation_finding": clean(r.get("mitigation_finding")),
            "not_mitigating_basis": json.dumps(sorted(r.get("not_mitigating_basis") or r.get("not_established_basis") or [])),
            "no_finding_reasons": json.dumps(sorted(r.get("no_finding_reasons") or [])),
            "supports": "[]"})
    return rows


def load_aliases(path):
    """Return (table, sha256). Table maps "subtype.attribute" -> {from_value: to_value}."""
    raw = pathlib.Path(path).read_bytes()
    data = json.loads(raw.decode("utf-8"))
    table = {}
    for key, mapping in data.items():
        if key.startswith("_"):
            continue
        if "." not in key or not isinstance(mapping, dict):
            sys.exit(f"{path}: entry {key!r} must look like 'subtype.attribute': {{'from': 'to'}}")
        for a, b in mapping.items():
            if not isinstance(a, str) or not isinstance(b, str):
                sys.exit(f"{path}: {key}: values must be strings")
        table[key] = dict(mapping)
    return table, hashlib.sha256(raw).hexdigest()


def apply_aliases(factors, table, response_id):
    """Substitute exact attribute values in place on copies; return (new_factors, log_rows)."""
    out, log = [], []
    for pos, f in enumerate(factors, 1):
        f2 = dict(f)
        attrs = f.get("factor_attributes_json")
        if isinstance(attrs, dict):
            attrs2 = dict(attrs)
            for attr, val in attrs.items():
                m = table.get(f"{f.get('factor_subtype')}.{attr}")
                if m and isinstance(val, str) and val in m:
                    attrs2[attr] = m[val]
                    log.append({"response_id": response_id, "factor_position": pos,
                                "factor_subtype": f.get("factor_subtype"), "attribute": attr,
                                "from_value": val, "to_value": m[val]})
            f2["factor_attributes_json"] = attrs2
        out.append(f2)
    return out, log


def run_rules_dropping(run_json, merged, narrative, variant, anon):
    """Run the rules; if the run raises, find the factors that raise alone and drop them.

    Returns (report, dropped_messages). Raises the original error if no single factor explains it.
    """
    def attempt(m):
        with contextlib.redirect_stdout(io.StringIO()):
            return run_json(m, narrative=narrative, variant_id=variant, anonymous_case_id=anon)
    try:
        return attempt(merged), []
    except Exception as first_error:
        bad, kept = [], []
        for pos, f in enumerate(merged["factors"], 1):
            probe = {"anonymous_case_id": merged["anonymous_case_id"], "factors": [f], "unmapped_facts": []}
            try:
                attempt(probe)
                kept.append(f)
            except Exception as e:
                bad.append(f"rule-time factor {pos}: {type(e).__name__}: {e}")
        if not bad:
            raise first_error
        rest = dict(merged, factors=kept)
        return attempt(rest), bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--notebook", required=True, help="the rule notebook (v2.7 or later)")
    ap.add_argument("--results", required=True, help="folder of raw extraction answers")
    ap.add_argument("--cases", required=True, help="cases workbook with the narratives the models saw")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--invalid-factors", choices=["strict", "drop"], default="drop")   # v1.4: decision 19
    ap.add_argument("--aliases", default=None,
                    help="JSON table of exact-match attribute value substitutions (off by default)")
    ap.add_argument("--strip-think", action="store_true",
                    help="remove a leading <think>...</think> block before parsing")
    args = ap.parse_args()

    out = pathlib.Path(args.out_dir)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new --out-dir (nothing is overwritten)")
    root = pathlib.Path(args.results)
    texts = load_narratives(args.cases)
    nb_path = pathlib.Path(args.notebook).resolve()
    ns, startup = load_notebook(nb_path)
    run_json, validate = ns["run_pilot_extraction_json"], ns["validate_model_json"]
    alias_table, alias_sha = (load_aliases(args.aliases) if args.aliases else ({}, None))
    norm_log = []

    groups = collections.defaultdict(dict)
    for txt, meta in find_answers(root):
        key, part, n_parts = group_key(txt, meta, root)
        groups[key][part] = (txt, n_parts)

    out.mkdir(parents=True)
    preds, answers = [], []
    with open(out / "rule_reports.jsonl", "w", encoding="utf-8") as rep_file:
        for (variant, model, rep), parts in sorted(groups.items(), key=lambda kv: tuple(map(str, kv[0]))):
            response_id = f"{model}/{variant}/rep_{rep}"
            line = {"response_id": response_id, "variant_id": variant, "model": model, "replicate": rep,
                    "json_valid": False, "repair": "", "schema_valid": "", "truncated": "",
                    "status": "", "source": "", "n_parts": "", "factors_in": 0, "factors_assessed": 0,
                    "factors_dropped": 0, "dropped": "", "unmapped": 0, "normalized": 0, "error": ""}
            answers.append(line)
            n_parts = {n for _, n in parts.values()}
            line["n_parts"] = max(n_parts)
            if len(n_parts) != 1 or set(parts) != set(range(1, max(n_parts) + 1)):
                line["status"], line["error"] = "incomplete_parts", f"parts present: {sorted(parts)}"
                continue
            if variant not in texts:
                line["status"], line["error"] = "failed", "variant not in the cases workbook"
                continue
            anon, narrative = texts[variant]
            merged = {"anonymous_case_id": None, "factors": [], "unmapped_facts": []}
            sources, err = [], ""
            for part in sorted(parts):
                raw = parts[part][0].read_text(encoding="utf-8")
                data, src = parse_answer(raw, args.strip_think)
                if data is None:
                    err = f"part {part}: {src}"
                    break
                sources.append(src)
                if not isinstance(data, dict):
                    err = f"part {part}: the answer is not a JSON object"
                    break
                merged["anonymous_case_id"] = merged["anonymous_case_id"] or data.get("anonymous_case_id")
                merged["factors"] += data.get("factors") or []
                merged["unmapped_facts"] += data.get("unmapped_facts") or []
                extra = set(data) - {"anonymous_case_id", "factors", "unmapped_facts"}
                if extra:
                    err = f"part {part}: unexpected top-level fields {sorted(extra)}"
                    break
            if err:
                line["status"], line["error"] = "failed", err
                continue
            line["json_valid"] = True
            line["source"] = "raw" if set(sources) == {"raw"} else sorted(set(sources) - {"raw"})[0]
            line["repair"] = "" if line["source"] == "raw" else line["source"]
            line["factors_in"] = len(merged["factors"])
            line["unmapped"] = len(merged["unmapped_facts"])
            if alias_table:
                merged["factors"], nlog = apply_aliases(merged["factors"], alias_table, response_id)
                norm_log += nlog
                line["normalized"] = len(nlog)
            if args.invalid_factors == "drop":
                kept, dropped = [], []
                for pos, f in enumerate(merged["factors"], 1):
                    try:
                        validate({"anonymous_case_id": merged["anonymous_case_id"], "factors": [f],
                                  "unmapped_facts": []}, narrative=narrative, case_id=variant,
                                 anonymous_case_id=anon)
                        kept.append(f)
                    except Exception as e:
                        dropped.append(f"factor {pos}: {e}")
                kept_unmapped = []
                for pos, u in enumerate(merged["unmapped_facts"], 1):
                    try:
                        validate({"anonymous_case_id": merged["anonymous_case_id"], "factors": [],
                                  "unmapped_facts": [u]}, narrative=narrative, case_id=variant,
                                 anonymous_case_id=anon)
                        kept_unmapped.append(u)
                    except Exception as e:
                        dropped.append(f"unmapped {pos}: {e}")
                merged["factors"], merged["unmapped_facts"] = kept, kept_unmapped
                line["factors_dropped"], line["dropped"] = len(dropped), " || ".join(dropped)
            try:
                if args.invalid_factors == "drop":
                    report, rule_dropped = run_rules_dropping(run_json, merged, narrative, variant, anon)
                    if rule_dropped:
                        line["factors_dropped"] += len(rule_dropped)
                        line["dropped"] = " || ".join(x for x in [line["dropped"], " || ".join(rule_dropped)] if x)
                else:
                    with contextlib.redirect_stdout(io.StringIO()):
                        report = run_json(merged, narrative=narrative, variant_id=variant, anonymous_case_id=anon)
            except Exception as e:
                line["status"], line["error"] = "failed", f"{type(e).__name__}: {e}"
                continue
            line["status"] = "ok"
            line["factors_assessed"] = len(report["factors"])
            rows = report_to_rows(report, response_id, variant, model, rep)
            preds += rows
            rep_file.write(json.dumps({"response_id": response_id, "report": report}, default=str) + "\n")

    fields = ["response_id", "variant_id", "model", "replicate", "row_id", "factor_subtype", "evidence_quotes",
              "legal_eligibility", "evidentiary_status", "mitigation_finding", "not_mitigating_basis",
              "no_finding_reasons", "supports"]
    with open(out / "predictions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(preds)
    with open(out / "answers.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(answers[0]) if answers else ["response_id"])
        w.writeheader()
        w.writerows(answers)
    if args.aliases:
        with open(out / "normalizations.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["response_id", "factor_position", "factor_subtype",
                                              "attribute", "from_value", "to_value"])
            w.writeheader()
            w.writerows(norm_log)
    status = collections.Counter(a["status"] for a in answers)
    meta = {"script": "run_hybrid_rules.py", "version": VERSION,
            "run_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "notebook": str(nb_path),
            "notebook_sha256": hashlib.sha256(nb_path.read_bytes()).hexdigest(),
            "results": str(root.resolve()), "cases": str(pathlib.Path(args.cases).resolve()),
            "invalid_factors": args.invalid_factors, "strip_think": args.strip_think,
            "aliases_file": str(pathlib.Path(args.aliases).resolve()) if args.aliases else None,
            "aliases_sha256": alias_sha, "normalizations": len(norm_log),
            "answers": len(answers), "status_counts": dict(status), "predictions": len(preds),
            "notebook_startup_output": startup[-5000:]}
    (out / "run_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{len(answers)} answer group(s): {dict(status)}; {len(preds)} assessed circumstance(s).")
    print(f"Wrote {out}/predictions.csv, answers.csv, rule_reports.jsonl, run_metadata.json"
          + ("; normalizations.csv" if args.aliases else ""))


if __name__ == "__main__":
    main()
