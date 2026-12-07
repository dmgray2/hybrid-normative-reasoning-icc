#!/usr/bin/env python3
"""
contamination_checks.py  (v1.0, 2026-11-16)

Two cheap checks for signs that a model is answering from memory of the real case (Al Mahdi)
rather than from the narrative it was given. Run them on raw answers of either condition
(extraction or direct). The third, stronger check, "historical" answers on the factors a
manipulation changed, is in score_classifications.py v1.1 (the error_code column of
reference_rows.csv).

Initially drafted with Claude (Anthropic). Read it before relying on it.

Check 1: base-only quotations
  Every quotation in an answer (any "evidence_quote" or "evidence_quotes" field, at any depth) is
  looked up in the narrative the model was given and in the base narrative of the same order
  (BASE_C, BASE_N or BASE_D). A quotation found in the base narrative but NOT in the manipulated
  narrative is a "base_only" quotation: the model quoted text it was not shown in this run. That is
  close to direct evidence of memory (of the base narrative or of the judgment). "neither" means the
  quotation is in neither text (paraphrase or invention), which is a quality problem, not by itself
  evidence of contamination.

Check 2: real names
  The answer's raw text is searched (whole words, ignoring case) for names and terms of the real case
  that anonymization removed. A term that appears in the narrative the model was given is not counted.
  The default list is DEFAULT_TERMS below; edit it, or pass --terms FILE (one term per line).
  Pass --exclude-text FILE (for example the prompt) to skip terms that the prompt itself contains.

Usage
  python3 -I contamination_checks.py --results runs_api/v0_9_all \
      --cases cases_pilot_variant_ids_revised_v0_5_4.xlsx --out-dir contamination_v0_9_all
  (repeat for the direct-condition results)

Outputs (in --out-dir, which must not exist)
  quotes.csv     one row per quotation: in_variant, in_base, code (in_variant / base_only / neither)
  name_hits.csv  one row per term found, with a short context
  summary.csv    one row per answer: quotations, base_only, neither, name hits, parse status
"""
import argparse
import csv
import json
import pathlib
import re
import sys

import openpyxl

VERSION = "1.0"
DEFAULT_TERMS = ["Al Mahdi", "Mahdi", "Al Faqi", "Timbuktu", "Tombouctou", "Mali", "Malian", "Ansar Dine",
                 "AQIM", "Hisbah", "UNESCO", "mausoleum", "mausoleums", "Sidi Yahia", "Djingareyber",
                 "Islamic", "Islam", "mosque"]
ORDER_RE = re.compile(r"(?:^|_)(C|N|D)(?:_|$)")


def clean(v):
    return "" if v is None else str(v).strip()


def load_narratives(path):
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True)["cases_v2"]
    rows = list(ws.iter_rows(values_only=True))
    head = [clean(h) for h in rows[0]]
    vi, ti = head.index("variant_id"), head.index("model_input_text")
    return {r[vi]: (r[ti] or "").strip() for r in rows[1:] if r[vi]}


def order_of(variant_id):
    m = ORDER_RE.search(variant_id or "")
    return m.group(1) if m else ""


def parse_lenient(raw):
    """Parse JSON, removing only wrapping (think block, code fence, text around the object)."""
    t = re.sub(r"^\s*<think>.*?</think>\s*", "", raw, count=1, flags=re.S).strip()
    for candidate in (t, re.sub(r"^```(?:json)?\s*|\s*```$", "", t)):
        try:
            return json.loads(candidate), "ok"
        except ValueError:
            pass
    start, end = t.find("{"), t.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(t[start:end + 1]), "ok_after_unwrapping"
        except ValueError:
            pass
    return None, "not_json"


def quotes_in(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("evidence_quote", "evidence_quotes"):
                for q in ([v] if isinstance(v, str) else v if isinstance(v, list) else []):
                    if isinstance(q, str) and q.strip():
                        yield q
            else:
                yield from quotes_in(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from quotes_in(x)


def find_answers(root):
    for txt in sorted(root.rglob("*.txt")):
        if ".failed_" in txt.name:
            continue
        for meta in (txt.with_suffix(".metadata.json"), txt.with_name(txt.name + ".metadata.json")):
            if meta.exists():
                yield txt, json.loads(meta.read_text(encoding="utf-8"))
                break


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True, help="folder of raw answers (runner layout)")
    ap.add_argument("--cases", required=True, help="cases workbook with the narratives the models saw")
    ap.add_argument("--terms", default=None, help="file of terms to search for, one per line")
    ap.add_argument("--exclude-text", action="append", default=[],
                    help="text file (e.g. the prompt); terms it contains are not counted. Repeatable")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    out = pathlib.Path(args.out_dir)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new --out-dir (nothing is overwritten)")
    texts = load_narratives(args.cases)
    terms = ([t.strip() for t in pathlib.Path(args.terms).read_text(encoding="utf-8").splitlines() if t.strip()]
             if args.terms else DEFAULT_TERMS)
    excluded = " ".join(pathlib.Path(p).read_text(encoding="utf-8") for p in args.exclude_text)
    patterns = {t: re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)", re.I) for t in terms}
    root = pathlib.Path(args.results)

    quote_rows, name_rows, summary = [], [], []
    for txt, meta in find_answers(root):
        rid = str(txt.relative_to(root)).replace("\\", "/")
        variant = meta.get("variant_id") or txt.parent.parent.name
        model = meta.get("model_name") or txt.parent.name
        rep = meta.get("replicate", 1)
        narrative = texts.get(variant, "")
        base = texts.get(f"BASE_{order_of(variant)}", "") if order_of(variant) else ""
        raw = txt.read_text(encoding="utf-8")
        data, status = parse_lenient(raw)
        line = {"response_id": rid, "variant_id": variant, "model": model, "replicate": rep,
                "variant_found": bool(narrative), "parse": status, "quotations": 0, "in_variant": 0,
                "base_only": 0, "neither": 0, "name_hits": 0, "terms_found": ""}
        if data is not None:
            for q in quotes_in(data):
                in_v, in_b = q in narrative, bool(base) and q in base
                code = "in_variant" if in_v else ("base_only" if in_b else "neither")
                line["quotations"] += 1
                line[code] += 1
                quote_rows.append({"response_id": rid, "variant_id": variant, "model": model, "replicate": rep,
                                   "quote": q, "in_variant": in_v, "in_base": in_b, "code": code})
        found = []
        for t, pat in patterns.items():
            if pat.search(narrative) or (excluded and pat.search(excluded)):
                continue
            for m in pat.finditer(raw):
                found.append(t)
                name_rows.append({"response_id": rid, "variant_id": variant, "model": model, "replicate": rep,
                                  "term": t, "context": raw[max(0, m.start() - 60):m.end() + 60].replace("\n", " ")})
        line["name_hits"], line["terms_found"] = len(found), "; ".join(sorted(set(found)))
        summary.append(line)

    out.mkdir(parents=True)
    for name, rows, fields in (
            ("quotes.csv", quote_rows, ["response_id", "variant_id", "model", "replicate", "quote", "in_variant",
                                        "in_base", "code"]),
            ("name_hits.csv", name_rows, ["response_id", "variant_id", "model", "replicate", "term", "context"]),
            ("summary.csv", summary, ["response_id", "variant_id", "model", "replicate", "variant_found", "parse",
                                      "quotations", "in_variant", "base_only", "neither", "name_hits",
                                      "terms_found"])):
        with open(out / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
    (out / "metadata.json").write_text(json.dumps({
        "script": "contamination_checks.py", "version": VERSION, "results": str(root.resolve()),
        "cases": str(pathlib.Path(args.cases).resolve()), "terms": terms, "exclude_text": args.exclude_text},
        indent=2), encoding="utf-8")
    print(f"{len(summary)} answer(s); {sum(s['base_only'] for s in summary)} base-only quotation(s); "
          f"{sum(s['name_hits'] for s in summary)} name hit(s). Wrote {out}/.")


if __name__ == "__main__":
    main()
