#!/usr/bin/env python3
"""
check_alignment.py  (v1.1, 2026-11-22)

Run this after ANY change to the taxonomy, the extraction prompt, the direct prompt, the gold or the rule
notebook. It checks that the documents still agree with one another, writes a workbook, and prints a short
verdict. It changes nothing and calls no API. Written with Claude (Anthropic); read it before relying on it.

Documents
  T  taxonomy (.docx)           P  extraction prompt (.txt)     D  direct prompt (.txt) and its schema (.json)
  G  master gold (.xlsx)        S  rule notebook (.ipynb)

Checks (sheet name in brackets)
  1. [Subtypes]        the family/subtype lists in T, P, D and S are identical; every gold subtype is in S.
  2. [Fact statuses]   the fact_status values of S, T, P, D and the gold's narrative_fact_status values.
  3. [Output values]   eligibility, evidentiary status, finding, not-mitigating basis and no-finding reasons:
                       S's constants against D's prompt text, D's schema enums, the values the gold's ref_*
                       columns use, and the taxonomy's section-6 note.
  4. [Versions]        the version labels in S's settings cell against the version numbers in the file names.
  5. [Attributes ...]  attribute keys and values across T, P, G and S (compare_four_way.py, run here).
  6. [Gold structure]  (v1.1) the things that make Excel offer to "repair" the gold: every table's column names equal its
                       header cells; no header cell outside the table; exactly one definedNames element in workbook.xml.

Verdict
  ERROR   a disagreement the pipeline will trip over (for example a finding value the gold uses that the
          notebook does not know, or a subtype missing from one list). Exit status 1.
  NOTE    a known, documented difference (for example the direct prompt's extra values unresolved and
          not_assessed, which the scorer maps to blank; or reason codes only the rules can produce).
  The attribute sheets are for reading, not a verdict: see compare_four_way.py's own notes.

Usage (repository folder, conda env mitigation)
  python3 -I scripts/pipeline_v1_4/check_alignment.py \
    --taxonomy "<taxonomy .docx>" --prompt extraction_kit_v0_9/prompts/extraction_prompt_v0_12.txt \
    --direct-prompt extraction_kit_v0_9/prompts/direct_assessment_prompt_v1_2.txt \
    --direct-schema extraction_kit_v0_9/schemas/direct_assessment_schema_v1_2.json \
    --gold annotations/draft/al_mahdi_master_gold_v0_5_19.xlsx \
    --notebook notebooks/mitigation_pipeline_2_9_gold_v0_5_19.ipynb \
    --cases "<cases workbook>" --out audit/alignment_<date>.xlsx
"""
import argparse
import collections
import json
import pathlib
import re
import subprocess
import sys
import zipfile

import openpyxl

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_hybrid_rules as hr            # noqa: E402
import audit_prompt_vs_rules as au       # noqa: E402

VERSION = "1.1"
# Values the direct prompt may use beyond the rules' own, mapped to blank by score_classifications.py.
DIRECT_EXTRAS = {"legal_eligibility": {"unresolved"}, "mitigation_finding": {"not_assessed"}}
# Reasons only the rule engine can produce (they describe the engine, not the law).
SYSTEM_ONLY_REASONS = {"rule_not_implemented", "encoded_rule_conflict"}


def docx_paragraphs(path):
    x = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    return [re.sub(r"<[^>]+>", "", p).strip() for p in re.findall(r"<w:p[ >].*?</w:p>", x, flags=re.S)]


def taxonomy_tree(paras):
    """The tree drawing: '├── family', '│   ├── subtype'. Under the LAST family ('└── family') the children
    have no bar, so after it every '├──'/'└──' line is a subtype, until the drawing ends."""
    tree, fam, last = collections.OrderedDict(), None, False
    for p in paras:
        child = re.fullmatch(r"│\s+[├└]── ([a-z_]+)", p)
        top = re.fullmatch(r"([├└])── ([a-z_]+)", p)
        if child and fam:
            tree[fam].append(child.group(1))
        elif top and last:
            tree[fam].append(top.group(2))
        elif top:
            fam = top.group(2); tree[fam] = []
            last = top.group(1) == "└"
        elif tree and last and tree[fam]:
            break
    return tree


def prompt_tree(text):
    tree, on = collections.OrderedDict(), False
    for line in text.splitlines():
        if line.startswith("TAXONOMY"):
            on = True
            continue
        if on:
            m = re.fullmatch(r"([a-z_]+): ([a-z_, ]+)", line.strip())
            if m:
                tree[m.group(1)] = [s.strip() for s in m.group(2).split(",")]
            elif tree:
                break
    return tree


def statuses_from_prompt(text):
    m = re.search(r"STATUS VALUES \(fact_status\):\s*([a-z_, ]+)\.", text)
    if m:
        return {s.strip() for s in m.group(1).split(",")}
    out, on = set(), False
    for line in text.splitlines():
        if line.startswith("STATUS VALUES"):
            on = True
            continue
        if on:
            m = re.match(r"([a-z_]+):", line)
            if m:
                out.add(m.group(1))
            elif out:
                break
    return out


def direct_values(text):
    """Allowed values as the direct prompt states them."""
    v = {}
    for field in ("legal_eligibility", "evidentiary_status", "mitigation_finding"):
        m = re.search(r'"%s": "<([^>]+)>"' % field, text)
        v[field] = {s.strip() for s in m.group(1).split("|")} if m else set()
    m = re.search(r"not_mitigating_basis:([^\n]*)", text)
    v["basis"] = set(re.findall(r'"([a-z_]+)"', m.group(1))) if m else set()
    sec = text.split("REASON CODES", 1)[1].split("\n\n", 1)[0] if "REASON CODES" in text else ""
    v["reasons"] = set(re.findall(r"^\s{2,}([a-z_]+)\s{2,}", sec, flags=re.M))
    return v


def schema_enums(path):
    found = collections.defaultdict(set)

    def walk(o):
        if isinstance(o, dict):
            for k, val in o.items():
                if isinstance(val, dict) and "enum" in val and k in ("legal_eligibility", "evidentiary_status",
                                                                      "mitigation_finding", "fact_status"):
                    found[k] |= set(val["enum"])
                if isinstance(val, dict) and k in ("not_mitigating_basis", "no_finding_reasons") and "items" in val:
                    found["basis" if k == "not_mitigating_basis" else "reasons"] |= set(val["items"].get("enum", []))
                if k == "not_established_basis":
                    found["OLD_KEY_not_established_basis"].add("present")
                walk(val)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(json.loads(pathlib.Path(path).read_text()))
    return found


def gold_values(path):
    ws = openpyxl.load_workbook(path, data_only=True)["Master Gold"]
    rows = list(ws.iter_rows(values_only=True))
    head = rows[0]
    out = collections.defaultdict(set)
    subtypes = set()
    for r in rows[1:]:
        d = dict(zip(head, r))
        subtypes.add(d.get("factor_subtype"))
        for col, key in (("ref_legal_eligibility", "legal_eligibility"), ("ref_evidentiary_status", "evidentiary_status"),
                         ("ref_mitigation_finding", "mitigation_finding"), ("narrative_fact_status", "fact_status"),
                         ("case_fact_status", "fact_status")):
            if d.get(col):
                out[key].add(str(d[col]))
        for col, key in (("ref_not_mitigating_basis", "basis"), ("ref_not_established_basis", "basis"),
                         ("ref_no_finding_reasons", "reasons")):
            if d.get(col):
                out[key] |= set(json.loads(d[col]))
        if "ref_not_established_basis" in head:
            out["OLD_COLUMN_ref_not_established_basis"].add("present")
    return out, subtypes - {None}


def gold_structure(path):
    """Problems that make Excel repair the workbook (see the 2026-11-22 table fix)."""
    from xml.dom import minidom
    problems, rows = [], []
    z = zipfile.ZipFile(path)
    dom = minidom.parseString(z.read("xl/workbook.xml"))
    n_dn = len(dom.getElementsByTagName("definedNames"))
    rows.append(["workbook.xml", "definedNames elements", n_dn, "ok" if n_dn <= 1 else "PROBLEM"])
    if n_dn > 1:
        problems.append(f"workbook.xml has {n_dn} definedNames elements (Excel repairs the file)")
    wb = openpyxl.load_workbook(path)
    for ws in wb.worksheets:
        for name, t in ws.tables.items():
            tbl = t if hasattr(t, "tableColumns") else ws.tables[name]
            ref = tbl.ref
            first, last = ref.split(":")
            c0 = openpyxl.utils.column_index_from_string(re.match(r"[A-Z]+", first).group())
            c1 = openpyxl.utils.column_index_from_string(re.match(r"[A-Z]+", last).group())
            header = [ws.cell(1, c).value for c in range(c0, c1 + 1)]
            names = [tc.name for tc in tbl.tableColumns]
            ok = header == names
            rows.append([ws.title, f"table {name} {ref}: column names = header cells", ok, "ok" if ok else "PROBLEM"])
            if not ok:
                bad = [(h, n) for h, n in zip(header, names) if h != n]
                problems.append(f"{ws.title}: table {name} column names differ from the header cells {bad[:3]}")
            outside = [ws.cell(1, c).value for c in range(c1 + 1, ws.max_column + 1) if ws.cell(1, c).value]
            rows.append([ws.title, f"header cells right of table {name}", len(outside), "ok" if not outside else "PROBLEM"])
            if outside:
                problems.append(f"{ws.title}: header cells outside table {name} (they would not sort with their rows): {outside[:3]}")
    return problems, rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("taxonomy", "prompt", "direct-prompt", "direct-schema", "gold", "notebook", "cases", "out"):
        ap.add_argument("--" + a, required=True)
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    if out.exists():
        sys.exit(f"{out} already exists; choose a new name")
    ns, _ = hr.load_notebook(pathlib.Path(args.notebook).resolve())
    paras = docx_paragraphs(args.taxonomy)
    ptext = pathlib.Path(args.prompt).read_text(encoding="utf-8")
    dtext = pathlib.Path(args.direct_prompt).read_text(encoding="utf-8")
    findings = []                     # (level, check, detail)

    def say(level, check, detail):
        findings.append((level, check, detail))

    # 1. subtypes
    trees = {"taxonomy": taxonomy_tree(paras), "extraction prompt": prompt_tree(ptext),
             "direct prompt": prompt_tree(dtext), "notebook": {f: list(s) for f, s in ns["TAXONOMY"].items()}}
    sub_rows = []
    allsubs = sorted({(f, s) for t in trees.values() for f, ss in t.items() for s in ss})
    for f, s in allsubs:
        have = {k: s in t.get(f, []) for k, t in trees.items()}
        sub_rows.append([f, s, *["yes" if have[k] else "NO" for k in trees]])
        if not all(have.values()):
            say("ERROR", "subtypes", f"{f}/{s} missing from: {', '.join(k for k, v in have.items() if not v)}")
    counts = {k: sum(len(v) for v in t.values()) for k, t in trees.items()}
    say("NOTE", "subtypes", f"subtype counts: {counts}")
    gvals, gsubs = gold_values(args.gold)
    for s in sorted(gsubs - set(ns["ALL_SUBTYPES"])):
        say("ERROR", "subtypes", f"gold uses subtype {s}, which the notebook does not know")

    # 2. fact statuses
    st = {"notebook": set(ns["VALID_STATUSES"]),
          "taxonomy": set(re.findall(r"[a-z_]+", next((p.split("Use exactly:")[1].split(".")[0]
                                                         for p in paras if "Fact status: Use exactly" in p), ""))),
          "extraction prompt": statuses_from_prompt(ptext), "direct prompt": statuses_from_prompt(dtext),
          "gold (used)": gvals["fact_status"]}
    st_rows = [[v, *["yes" if v in s else "-" for s in st.values()]] for v in sorted(set().union(*st.values()))]
    for k, s in st.items():
        extra = s - st["notebook"]
        if extra:
            say("ERROR", "fact statuses", f"{k} uses {sorted(extra)}, unknown to the notebook")
        missing = st["notebook"] - s
        if missing and k != "gold (used)":
            say("NOTE", "fact statuses", f"{k} does not list {sorted(missing)}")

    # 3. output values
    nb = {"legal_eligibility": set(ns["ELIGIBILITY_VALUES"]), "evidentiary_status": set(ns["EVIDENTIARY_VALUES"]),
          "mitigation_finding": set(ns["FINDING_VALUES"]),
          "basis": set(ns.get("NOT_MITIGATING_BASES") or ns.get("NOT_ESTABLISHED_BASES") or ()),
          "reasons": set(ns["NO_FINDING_REASONS"])}
    dv, se = direct_values(dtext), schema_enums(args.direct_schema)
    taxnote = " ".join(p for p in paras if p.startswith("Separated output model"))
    out_rows = []
    for field, values in nb.items():
        extras = DIRECT_EXTRAS.get(field, set())
        for src, got in (("direct prompt", dv.get(field, set())), ("direct schema", se.get(field, set()))):
            if field == "reasons":
                miss = values - got - SYSTEM_ONLY_REASONS
            else:
                miss = values - got
            if miss:
                say("ERROR", "output values", f"{src} lacks {field} value(s) {sorted(miss)}")
            unknown = got - values - extras
            if unknown:
                say("ERROR", "output values", f"{src} uses {field} value(s) {sorted(unknown)} the notebook does not know")
        g = gvals.get(field, set())
        if g - values:
            say("ERROR", "output values", f"gold ref values for {field} not known to the notebook: {sorted(g - values)}")
        tmiss = sorted(v for v in values if v not in taxnote)
        if field != "evidentiary_status" or tmiss:
            if tmiss:
                say("NOTE" if not taxnote else "ERROR", "output values",
                    f"taxonomy section-6 note does not mention {field} value(s) {tmiss}")
        for v in sorted(values | dv.get(field, set()) | se.get(field, set()) | g):
            out_rows.append([field, v, "yes" if v in values else "-", "yes" if v in dv.get(field, set()) else "-",
                             "yes" if v in se.get(field, set()) else "-", "yes" if v in g else "-",
                             "yes" if v in taxnote else "-"])
    for k in ("OLD_KEY_not_established_basis",):
        if k in se:
            say("ERROR", "output values", "direct schema still uses the key not_established_basis")
    if "OLD_COLUMN_ref_not_established_basis" in gvals:
        say("ERROR", "output values", "gold still has the column ref_not_established_basis")
    say("NOTE", "output values", f"direct-prompt extras mapped to blank by the scorer: {DIRECT_EXTRAS}; "
                                 f"reasons only the rules produce: {sorted(SYSTEM_ONLY_REASONS)}")

    # 4. versions
    num = lambda p: (re.search(r"v(\d+)_(\d+)(?:_(\d+))?", pathlib.Path(p).stem) or [None])
    def file_version(p):
        m = re.search(r"v(\d+(?:_\d+)+)", pathlib.Path(p).stem)
        return m.group(1).replace("_", ".") if m else None
    ver_rows = []
    for label, setting, path in (("gold", "GOLD_VERSION", args.gold), ("taxonomy", "TAXONOMY_VERSION", args.taxonomy),
                                 ("extraction prompt", "PROMPT_VERSION", args.prompt)):
        fv, sv = file_version(path), ns.get(setting)
        ver_rows.append([label, setting, sv, fv, "ok" if fv == sv else "DIFFERENT"])
        if fv != sv:
            say("ERROR", "versions", f"notebook {setting} = {sv} but the {label} file is v{fv}")

    # 6. gold structure
    gs_problems, gs_rows = gold_structure(args.gold)
    for p_ in gs_problems:
        say("ERROR", "gold structure", p_)

    # 5. attributes (four-way), in a temporary workbook, then copied in
    tmp = out.with_name(out.stem + "_attributes_tmp.xlsx")
    if tmp.exists():
        tmp.unlink()
    r = subprocess.run([sys.executable, "-I", str(HERE / "compare_four_way.py"), "--notebook", args.notebook,
                        "--prompt", args.prompt, "--gold", args.gold, "--taxonomy", args.taxonomy,
                        "--cases", args.cases, "--out", str(tmp)], capture_output=True, text=True)
    if r.returncode != 0:
        say("ERROR", "attributes", f"compare_four_way.py failed: {r.stderr[-500:]}")
        attr_wb = None
    else:
        attr_wb = openpyxl.load_workbook(tmp)
        say("NOTE", "attributes", r.stdout.strip().splitlines()[-2] if r.stdout.strip() else "")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Verdict"
    ws.append(["level", "check", "detail"])
    order = {"ERROR": 0, "NOTE": 1}
    for f in sorted(findings, key=lambda t: order[t[0]]):
        ws.append(list(f))
    ws.column_dimensions["C"].width = 140

    def sheet(title, head, rows):
        s = wb.create_sheet(title)
        s.append(head)
        for row in rows:
            s.append(row)
        s.freeze_panes = "A2"
    sheet("Subtypes", ["family", "subtype", *trees], sub_rows)
    sheet("Fact statuses", ["value", *st], st_rows)
    sheet("Output values", ["field", "value", "notebook", "direct prompt", "direct schema", "gold ref (used)",
                            "taxonomy note"], out_rows)
    sheet("Versions", ["document", "notebook setting", "setting value", "file version", "check"], ver_rows)
    sheet("Gold structure", ["sheet", "check", "value", "verdict"], gs_rows)
    if attr_wb is not None:
        for name in ("Attention", "All keys", "Value conflicts", "Global"):
            src = attr_wb[name]
            sheet("Attributes " + name if name != "All keys" else "Attributes all keys",
                  [c.value for c in src[1]], [[c.value for c in row] for row in src.iter_rows(min_row=2)])
        tmp.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    n = collections.Counter(f[0] for f in findings)
    print(f"check_alignment.py v{VERSION}: {n.get('ERROR', 0)} error(s), {n.get('NOTE', 0)} note(s). Wrote {out}")
    for f in findings:
        if f[0] == "ERROR":
            print("  ERROR", f[1], "-", f[2])
    sys.exit(1 if n.get("ERROR") else 0)


if __name__ == "__main__":
    main()
