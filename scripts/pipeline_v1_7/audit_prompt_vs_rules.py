#!/usr/bin/env python3
"""
audit_prompt_vs_rules.py  (v1.1, 2026-11-20)

Checks the extraction PROMPT against the RULE NOTEBOOK, without any API call and without changing either.
Initially drafted with Claude (Anthropic). Read it before relying on it.

Three checks, written to one workbook:

  1. LOOKUPS      Which attribute keys do the rules actually look at? The attributes of every factor are
                  wrapped so that each lookup (get, [], in, iteration) is recorded, including lookups of keys
                  that are absent. Compared with the keys the prompt's vocabulary names.
                    - looked up by the rules but not named in the prompt  -> the rules may be starved of an input
                    - named in the prompt but never looked up              -> harmless, but unused (or a missing rule)
  2. VALUE PROBE  For every attribute whose allowed values the prompt lists, each allowed value is put, one at a
                  time, on a realistic record of that subtype (taken from the gold, or a minimal synthetic one),
                  and the rules' output is compared with the output when the attribute is absent.
                    raises       the rules reject the value (a model that follows the prompt would still fail)
                    no effect    the rules treat the value exactly as if the attribute were missing
                    changes      the rules use the value
  3. MODEL VALUES (needs --results) Attribute values in real model answers that are outside the prompt's list, and
                  attribute keys the models used that no rule ever looks up.

Limits
  - It compares the prompt with the rules, not the rules with the law.
  - The probe changes one attribute at a time; interactions between attributes are not tested.
  - A lookup through a copy made before the rules see it (dict(a), {**a}) is not recorded; a key missing from the
    lookup list is therefore a question to check in the code, not proof that the rules ignore it.
  - Only enumerations written as (a | b | c) in the prompt are probed.

Usage (from the repository folder, conda env "mitigation" active)
  python3 -I scripts/pipeline_v1_3/audit_prompt_vs_rules.py \
      --notebook notebooks/mitigation_pipeline_2_7_gold_v0_5_18.ipynb \
      --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_10.txt \
      --gold annotations/draft/al_mahdi_master_gold_v0_5_18.xlsx \
      --cases "<cases workbook v0.5.3>" \
      --results runs_api/gpt54_extraction --results runs_api/gpt54_extraction_v0_10 \
      --out audit/prompt_vs_rules_2026-11-20.xlsx
"""
import argparse
import collections
import contextlib
import io
import json
import pathlib
import re
import sys

import openpyxl

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_hybrid_rules as hr  # noqa: E402  (its main() is not run on import)

VERSION = "1.1"
LOG = []   # (subtype, key, how, present)


class Tracked(dict):
    """A dict that records every lookup in the module-level LOG (so deep copies still log to one place)."""

    def __init__(self, data, owner):
        super().__init__(data)
        self.owner = owner

    def _note(self, key, how):
        LOG.append((self.owner, key, how, dict.__contains__(self, key)))

    def get(self, key, default=None):
        self._note(key, "get")
        return dict.get(self, key, default)

    def __getitem__(self, key):
        self._note(key, "[]")
        return dict.__getitem__(self, key)

    def __contains__(self, key):
        self._note(key, "in")
        return dict.__contains__(self, key)

    def pop(self, key, *default):
        self._note(key, "pop")
        return dict.pop(self, key, *default)

    def setdefault(self, key, default=None):
        self._note(key, "setdefault")
        return dict.setdefault(self, key, default)


# ------------------------------------------------------------------ prompt vocabulary
def split_top(text, sep="; "):
    parts, depth, cur, i = [], 0, "", 0
    while i < len(text):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if depth == 0 and text.startswith(sep, i):
            parts.append(cur)
            cur, i = "", i + len(sep)
            continue
        cur += ch
        i += 1
    if cur.strip():
        parts.append(cur)
    return parts


def parse_prompt(text):
    """Return (taxonomy {subtype: family}, vocab {subtype: {key: [allowed values] or None}})."""
    taxonomy = {}
    in_tax = False
    for line in text.splitlines():
        if line.startswith("TAXONOMY"):
            in_tax = True
            continue
        if in_tax:
            m = re.match(r"^(\w+): ([a-z_, ]+)$", line)
            if m:
                for s in m.group(2).split(","):
                    taxonomy[s.strip()] = m.group(1)
            elif line.strip() == "" and taxonomy:
                in_tax = False
    vocab = collections.defaultdict(dict)
    for line in text.splitlines():
        m = re.match(r"^- (\w+): (.*)$", line)
        if not m or m.group(1) not in taxonomy:
            continue
        sub = m.group(1)
        for part in split_top(m.group(2)):
            km = re.match(r"^\s*(\w+)\s*(?:\((.*)\))?\s*$", part, flags=re.S)
            if not km:
                km2 = re.match(r"^\s*(\w+)", part)
                if km2:
                    vocab[sub][km2.group(1)] = None
                continue
            key, inner = km.group(1), km.group(2)
            vals = None
            if inner and " | " in inner.split(",")[0].split(";")[0]:
                first = re.split(r"[;,]", inner)[0]
                cand = [v.strip() for v in first.split(" | ")]
                if all(re.fullmatch(r"[a-z0-9_\-]+", v) for v in cand):
                    vals = cand
            vocab[sub][key] = vals
    return taxonomy, vocab


# ------------------------------------------------------------------ gold-derived records
def gold_factors(gold_path):
    ws = openpyxl.load_workbook(gold_path, data_only=True)["Master Gold"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    out = []
    for r in rows[1:]:
        d = dict(zip(head, r))
        if str(d.get("narrative_present")).lower() != "true":
            continue
        attrs = d["narrative_factor_attributes_json"]
        out.append({"factor_family": d["factor_family"], "factor_subtype": d["factor_subtype"],
                    "fact_text": d["narrative_fact_text"], "fact_status": d["narrative_fact_status"],
                    "factor_attributes_json": json.loads(attrs) if isinstance(attrs, str) and attrs.strip() else {},
                    "evidence_quotes": [q.strip() for q in d["narrative_excerpt"].split(" | ") if q.strip()]})
    return out


def comparable(report_factors):
    """Strip echoes of the input so two outputs can be compared on what the rules decided."""
    drop = {"factor_attributes_json", "fact_text", "evidence_quote", "evidence_quotes", "factor_number", "factor_id",
            "variant_id", "case_id", "anonymous_case_id", "fact_status", "factor_family", "factor_subtype"}
    return json.dumps([{k: v for k, v in f.items() if k not in drop} for f in report_factors],
                      sort_keys=True, default=str)


def run_rules(ns, factors, narrative, anon, tracked=False):
    raw = {"anonymous_case_id": anon, "factors": factors, "unmapped_facts": []}
    records, _ = ns["validate_model_json"](raw, narrative=narrative, case_id="AUDIT", anonymous_case_id=anon)
    if tracked:
        for r in records:
            r["factor_attributes_json"] = Tracked(r["factor_attributes_json"], r["factor_subtype"])
    with contextlib.redirect_stdout(io.StringIO()):
        return ns["evaluate_full_pipeline"](records)


# ------------------------------------------------------------------ the three checks
def check_lookups(ns, gold, narrative, anon, vocab, model_factors):
    LOG.clear()
    run_rules(ns, [dict(f) for f in gold], narrative, anon, tracked=True)
    looked = collections.defaultdict(lambda: collections.Counter())
    for sub, key, how, present in LOG:
        looked[(sub, key)]["lookups"] += 1
        looked[(sub, key)]["present" if present else "absent"] += 1
        looked[(sub, key)]["via_" + how] += 1
    produced_gold = collections.defaultdict(int)
    for f in gold:
        for k in f["factor_attributes_json"]:
            produced_gold[(f["factor_subtype"], k)] += 1
    produced_models = collections.defaultdict(int)
    for f in model_factors:
        for k in (f.get("factor_attributes_json") or {}):
            produced_models[(f["factor_subtype"], k)] += 1
    rows = []
    spread = collections.defaultdict(set)
    for (sub, key) in looked:
        spread[key].add(sub)
    n_sub = len({sub for sub, _ in looked}) or 1
    keys = set(looked) | {(s, k) for s, d in vocab.items() for k in d}
    for sub, key in sorted(keys, key=lambda t: (t[0], str(t[1]))):
        c = looked.get((sub, key), collections.Counter())
        in_prompt = key in vocab.get(sub, {})
        rows.append({"subtype": sub, "key": key, "named_in_prompt": "yes" if in_prompt else "no",
                     "global_check": "yes" if len(spread.get(key, ())) >= max(4, n_sub // 3) else "no",
                     "rules_lookups": c.get("lookups", 0), "found_present": c.get("present", 0),
                     "found_absent": c.get("absent", 0),
                     "in_gold_records": produced_gold.get((sub, key), 0),
                     "in_model_answers": produced_models.get((sub, key), 0)})
    return rows


def check_probe(ns, gold, narrative, anon, vocab, taxonomy):
    quote = next(s for s in re.split(r"(?<=\.) ", narrative) if len(s) > 30)
    out = []
    for sub, keys in sorted(vocab.items()):
        enum_keys = {k: v for k, v in keys.items() if v}
        if not enum_keys:
            continue
        exemplars = [f for f in gold if f["factor_subtype"] == sub]
        exemplars.sort(key=lambda f: f["fact_status"] != "established")
        if exemplars:
            base, base_kind = json.loads(json.dumps(exemplars[0])), "gold record"
        else:
            base, base_kind = {"factor_family": taxonomy[sub], "factor_subtype": sub, "fact_text": "Synthetic record.",
                               "fact_status": "established", "factor_attributes_json": {},
                               "evidence_quotes": [quote]}, "synthetic"
        for key, values in enum_keys.items():
            absent = json.loads(json.dumps(base))
            absent["factor_attributes_json"].pop(key, None)
            try:
                ref = comparable(run_rules(ns, [absent], narrative, anon))
            except Exception as e:
                out.append({"subtype": sub, "key": key, "value": "(absent)", "result": "baseline raises",
                            "detail": f"{type(e).__name__}: {e}", "base": base_kind})
                continue
            for v in values:
                f = json.loads(json.dumps(base))
                f["factor_attributes_json"][key] = v
                try:
                    got = comparable(run_rules(ns, [f], narrative, anon))
                    result = "no effect" if got == ref else "changes"
                    detail = ""
                except Exception as e:
                    result, detail = "raises", f"{type(e).__name__}: {e}"
                out.append({"subtype": sub, "key": key, "value": v, "result": result, "detail": detail,
                            "base": base_kind})
    return out


def model_factors_from(results_dirs):
    facs, rows = [], []
    for d in results_dirs:
        root = pathlib.Path(d)
        for txt, meta in hr.find_answers(root):
            data, _ = hr.parse_answer(txt.read_text(encoding="utf-8"), False)
            if not isinstance(data, dict):
                continue
            label = f"{root.name}/{meta.get('variant_id') or txt.parent.parent.name}"
            for pos, f in enumerate(data.get("factors") or [], 1):
                if isinstance(f, dict) and isinstance(f.get("factor_attributes_json"), dict):
                    facs.append({"factor_subtype": f.get("factor_subtype"), "factor_attributes_json": f["factor_attributes_json"]})
                    rows.append((label, pos, f.get("factor_subtype"), f["factor_attributes_json"]))
    return facs, rows


def check_model_values(rows, vocab, looked_keys):
    out_vocab, unused = [], collections.Counter()
    seen = collections.Counter()
    for label, pos, sub, attrs in rows:
        for k, v in attrs.items():
            allowed = (vocab.get(sub, {}) or {}).get(k)
            if allowed and isinstance(v, str) and v not in allowed:
                seen[(sub, k, v)] += 1
                out_vocab.append({"answer": label, "factor_position": pos, "subtype": sub, "key": k, "value": v,
                                  "allowed": " | ".join(allowed)})
            if (sub, k) not in looked_keys:
                unused[(sub, k)] += 1
    unused_rows = [{"subtype": s, "key": k, "times_used_by_models": n} for (s, k), n in sorted(unused.items())]
    return out_vocab, unused_rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--notebook", required=True)
    ap.add_argument("--prompt", required=True, help="the extraction prompt template (v0.10 or any version)")
    ap.add_argument("--gold", required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--variant", default="BASE_C")
    ap.add_argument("--results", action="append", default=[], help="folder of raw extraction answers (repeatable)")
    ap.add_argument("--out", required=True, help="workbook to write (must not exist)")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new name (nothing is overwritten)")

    ns, _ = hr.load_notebook(pathlib.Path(args.notebook).resolve())
    for name in ("validate_model_json", "evaluate_full_pipeline"):
        if name not in ns:
            sys.exit(f"The notebook does not define {name}()")
    texts = hr.load_narratives(args.cases)
    anon, narrative = texts[args.variant]
    taxonomy, vocab = parse_prompt(pathlib.Path(args.prompt).read_text(encoding="utf-8"))
    if not taxonomy or not vocab:
        sys.exit("Could not read the taxonomy or the attribute vocabulary from the prompt")
    gold = gold_factors(args.gold)

    model_facs, model_rows = model_factors_from(args.results) if args.results else ([], [])
    lookups = check_lookups(ns, gold, narrative, anon, vocab, model_facs)
    probe = check_probe(ns, gold, narrative, anon, vocab, taxonomy)
    looked_keys = {(r["subtype"], r["key"]) for r in lookups if r["rules_lookups"]}
    oov, unused = check_model_values(model_rows, vocab, looked_keys) if args.results else ([], [])

    findings = []
    for r in lookups:
        if r["rules_lookups"] and r["named_in_prompt"] == "no" and r["global_check"] == "no":
            findings.append(("rules look for a key the prompt does not name", r["subtype"], r["key"], "",
                             f"looked up {r['rules_lookups']} time(s); present in gold records {r['in_gold_records']}"))
    for r in probe:
        if r["result"] in ("raises", "no effect", "baseline raises"):
            findings.append((f"allowed value: {r['result']}", r["subtype"], r["key"], r["value"], r["detail"]))
    agg = collections.Counter((r["subtype"], r["key"], r["value"]) for r in oov)
    for (s, k, v), n in sorted(agg.items()):
        findings.append(("model used a value outside the prompt's list", s, k, v, f"{n} time(s) in the answers read"))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Read me"
    for line in [
        "Prompt versus rule notebook audit  (audit_prompt_vs_rules.py v%s)" % VERSION,
        "Prompt: %s" % args.prompt, "Notebook: %s" % args.notebook, "Gold: %s" % args.gold,
        "Answers read: %s" % (", ".join(args.results) or "none"),
        "",
        "Findings: one line per problem. Lookups, Value probe and Model values hold the evidence.",
        "Nothing was changed. A finding is a question for the rule authors, not a verdict.",
        "'no effect' means the rules treat that allowed value exactly as if the attribute were absent.",
        "'raises' means the rules reject an allowed value.",
        "'global_check' = yes: the key is looked up on many subtypes (a blanket check), so it is not listed as a finding.",
        "Limits: one attribute at a time; lookups through a copy are not recorded; only (a | b | c) lists are probed."]:
        ws.append([line])
    ws.column_dimensions["A"].width = 120

    def sheet(title, header, rows_):
        s = wb.create_sheet(title)
        s.append(header)
        for r in rows_:
            s.append(list(r))
        for i, h in enumerate(header, 1):
            s.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(14, min(60, len(h) + 8))
        s.freeze_panes = "A2"

    sheet("Findings", ["kind", "subtype", "key", "value", "detail"], findings)
    sheet("Lookups", ["subtype", "key", "named_in_prompt", "global_check", "rules_lookups", "found_present", "found_absent",
                      "in_gold_records", "in_model_answers"], [list(r.values()) for r in lookups])
    sheet("Value probe", ["subtype", "key", "value", "result", "detail", "base"], [list(r.values()) for r in probe])
    sheet("Model values", ["answer", "factor_position", "subtype", "key", "value", "allowed"],
          [list(r.values()) for r in oov])
    sheet("Keys no rule reads", ["subtype", "key", "times_used_by_models"], [list(r.values()) for r in unused])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    c = collections.Counter(f[0] for f in findings)
    print(f"Wrote {out}")
    print(f"{len(lookups)} subtype/key pairs; {len(probe)} value probes; findings: {dict(c)}")


if __name__ == "__main__":
    main()
