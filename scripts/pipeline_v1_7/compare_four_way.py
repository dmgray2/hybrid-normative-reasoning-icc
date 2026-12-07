#!/usr/bin/env python3
"""
compare_four_way.py  (v1.0, 2026-11-20)

One row per (subtype, attribute key), showing which of the four documents carries it:
  T  taxonomy (.docx)         keys only (the taxonomy lists attribute names, not allowed values)
  P  extraction prompt        keys and, where written (a | b | c), allowed values
  G  master gold (.xlsx)      keys and the values actually used in the narrative attributes
  S  rule notebook (script)   keys the rules' schema names (with allowed values or true/false) and keys the rules
                              actually look up when run on the gold (instrumented, as in audit_prompt_vs_rules.py)

It changes nothing and calls no API. Written with Claude (Anthropic); read it before relying on it.

Flags are mechanical aids, not verdicts:
  script_input_not_requested   the script's schema or lookups use the key for this subtype, the prompt does not offer it
  value_conflict               the prompt, script or gold each name allowed values for the key and the sets differ
                               (gold values count only when the prompt or script lists an enumeration to compare with)
  prompt_gold_disagree         prompt and gold both carry the key but the gold uses a value the prompt does not list
  taxonomy_missing             prompt, gold or script uses the key, the taxonomy does not list it for this subtype
Pattern column: letters T P G S present, '-' absent (e.g. 'TPG-' = taxonomy, prompt, gold; not script).

Limits: key-name matching is exact, so two names for one idea (completed vs compensation_completed) show as two
separate rows, each present in different documents; read neighbouring rows together. Lookup detection misses lookups made
through a copy. Gold values are from one case (48 rows).

Usage (repository folder, conda env mitigation):
  python3 -I scripts/pipeline_v1_3/compare_four_way.py --notebook notebooks/mitigation_pipeline_2_8_gold_v0_5_18.ipynb \
    --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_11.txt --gold annotations/draft/al_mahdi_master_gold_v0_5_18.xlsx \
    --taxonomy "<taxonomy .docx>" --cases "<cases workbook>" --out audit/four_way_2026-11-20.xlsx
"""
import argparse, collections, json, pathlib, re, sys, zipfile
import openpyxl
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_hybrid_rules as hr            # noqa: E402
import audit_prompt_vs_rules as au       # noqa: E402

GLOBAL = "(global)"


def taxonomy_keys(path, subtypes):
    x = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    paras = [re.sub(r"<[^>]+>", "", p).strip() for p in re.findall(r"<w:p[ >].*?</w:p>", x, flags=re.S)]
    out = {}
    for i, p in enumerate(paras):
        if p in subtypes and p not in out:
            for q in paras[i + 1:i + 8]:
                if re.fullmatch(r"[a-z_]+(; [a-z_]+)*", q):
                    out[p] = q.split("; ")
                    break
    return out


def vals_of(spec):
    """Allowed values from a schema entry: a set of strings, or bool, else None."""
    if spec is bool:
        return {"true", "false"}
    if isinstance(spec, (set, frozenset, list, tuple)) and all(isinstance(v, str) for v in spec):
        return set(spec)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("notebook", "prompt", "gold", "taxonomy", "cases", "out"):
        ap.add_argument("--" + a, required=True)
    ap.add_argument("--variant", default="BASE_C")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new name")

    ns, _ = hr.load_notebook(pathlib.Path(args.notebook).resolve())
    anon, narrative = hr.load_narratives(args.cases)[args.variant]
    taxonomy, vocab = au.parse_prompt(pathlib.Path(args.prompt).read_text(encoding="utf-8"))
    tax = taxonomy_keys(args.taxonomy, set(taxonomy))
    gold = au.gold_factors(args.gold)

    # gold values per (subtype, key)
    gvals = collections.defaultdict(set)
    for f in gold:
        for k, v in f["factor_attributes_json"].items():
            for item in (v if isinstance(v, list) else [v]):
                gvals[(f["factor_subtype"], k)].add("true" if item is True else "false" if item is False else str(item))

    # script schema
    sch = {}
    for k, spec in ns["LOGIC_GLOBAL_ATTRIBUTES"].items():
        sch[(GLOBAL, k)] = vals_of(spec)
    for sub, d in ns["LOGIC_SUBTYPE_ATTRIBUTES"].items():
        for k, spec in d.items():
            sch[(sub, k)] = vals_of(spec)
    global_keys = {k for (s, k) in sch if s == GLOBAL}

    # script lookups (non-blanket)
    lk = au.check_lookups(ns, gold, narrative, anon, vocab, [])
    looked = {(r["subtype"], r["key"]): r["rules_lookups"] for r in lk if r["rules_lookups"] and r["global_check"] == "no"}

    subs = sorted(taxonomy)
    keys = set()
    for s in subs:
        keys |= {(s, k) for k in tax.get(s, [])} | {(s, k) for k in vocab.get(s, {})}
    keys |= {(s, k) for (s, k) in gvals}
    keys |= {(s, k) for (s, k) in sch if s != GLOBAL}
    keys |= set(looked)
    keys = {(s, k) for (s, k) in keys if s in taxonomy and k not in global_keys}

    rows, conflicts = [], []
    for (s, k) in sorted(keys):
        T = k in tax.get(s, [])
        P = k in vocab.get(s, {})
        G = (s, k) in gvals
        S = (s, k) in sch or (s, k) in looked
        pv = set(vocab.get(s, {}).get(k) or [])
        sv = sch.get((s, k)) or set()
        gv = gvals.get((s, k), set())
        flags = []
        if S and not P:
            flags.append("script_input_not_requested")
        if not T and (P or G or S):
            flags.append("taxonomy_missing")
        enums = {n: v for n, v in (("prompt", pv), ("script", sv)) if v}
        bool_like = {"true", "false"}
        if len(enums) == 2 and enums["prompt"] != enums["script"]:
            flags.append("value_conflict")
            conflicts.append((s, k, "prompt vs script", sorted(enums["prompt"] - enums["script"]),
                              sorted(enums["script"] - enums["prompt"])))
        for n, e in enums.items():
            if G and not gv <= e and not (gv <= bool_like and e == bool_like):
                extra = sorted(gv - e)
                if n == "prompt":
                    flags.append("prompt_gold_disagree")
                conflicts.append((s, k, f"gold vs {n}", extra, sorted(e - gv)))
        rows.append([s, k, ("T" if T else "-") + ("P" if P else "-") + ("G" if G else "-") + ("S" if S else "-"),
                     "; ".join(sorted(set(flags))), " | ".join(sorted(pv)), " | ".join(sorted(sv)),
                     " | ".join(sorted(gv)) if len(gv) <= 8 else f"{len(gv)} distinct values",
                     looked.get((s, k), 0)])

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Read me"
    for line in ["Four-way comparison (compare_four_way.py v1.0)",
                 f"Taxonomy: {args.taxonomy}", f"Prompt: {args.prompt}", f"Gold: {args.gold}", f"Script: {args.notebook}",
                 "", "Pattern column: T taxonomy, P prompt, G gold, S script (schema or rule lookups); '-' absent.",
                 "Flags are mechanical. 'Attention' sheet = rows with a flag other than taxonomy_missing.",
                 "Name differences for one idea (e.g. completed / compensation_completed) appear as separate rows; read neighbours together.",
                 "The taxonomy lists attribute names only, so values are compared for prompt, script and gold.",
                 f"Blanket checks the script makes on every subtype are listed on the Global sheet, not per subtype."]:
        ws.append([line])
    ws.column_dimensions["A"].width = 120
    head = ["subtype", "key", "pattern TPGS", "flags", "prompt values", "script values", "gold values", "script lookups on gold"]

    def sheet(title, rws, hd):
        s = wb.create_sheet(title)
        s.append(hd)
        for r in rws:
            s.append(r)
        for i, h in enumerate(hd, 1):
            s.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(14, min(55, len(h) + 10))
        s.freeze_panes = "C2"

    sheet("Attention", [r for r in rows if set(r[3].split("; ")) - {"taxonomy_missing", ""}], head)
    sheet("All keys", rows, head)
    sheet("Value conflicts", [list(c[:3]) + [", ".join(c[3]), ", ".join(c[4])] for c in conflicts],
          ["subtype", "key", "comparison", "in first, not second", "in second, not first"])
    sheet("Global", [[k, "; ".join(sorted(v)) if v else "(free)"] for (s, k), v in sorted(sch.items()) if s == GLOBAL],
          ["global attribute key", "script values"])
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    c = collections.Counter(f for r in rows for f in r[3].split("; ") if f)
    pat = collections.Counter(r[2] for r in rows)
    print(f"Wrote {out}\n{len(rows)} subtype/key rows; flags: {dict(c)}\npatterns: {dict(pat.most_common())}")


if __name__ == "__main__":
    main()
