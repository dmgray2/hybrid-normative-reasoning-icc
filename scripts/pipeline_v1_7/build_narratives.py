"""
build_narratives.py  (v1.2, 2026-12-05)

Rebuild the three base narratives (BASE_C, BASE_N, BASE_D) from the sentence inventory in
narrative_blocks_v10.xlsx, recompute their ordering measures, and (optionally) check them against the
cases workbook that the prompts were built from. Reads only; writes a NEW output folder.

v1.2 keeps only the order-building part of v1.1. Everything for narrative manipulations (the editing
worksheet, replacement sentences, variant gold) was removed, because no manipulation was run.

The three orders (73 sentences each, every sentence exactly once, word for word)
  C  chronological: paragraphs of whole blocks in event order.
  N  non-chronological: C's paragraphs kept whole and reordered by hand (operation -> aftermath ->
     background -> lead-up), so facts bearing on one consideration stay together.
  D  dispersed: single sentences arranged so that the sentences of each subtype, and of five linked
     pairs of subtypes, are spread evenly, with no two sentences from one original block adjacent.
     D was found on 2026-11-08 by simulated annealing (120,000 swap steps, random seed 20261108) and uses
     C's paragraph sizes. The resulting positions are recorded in the workbook; this script reads them.
     make_dispersed_order.py regenerates D from the seed and checks it against the recorded positions
     (Python 3.12+ required; see that script's header). N's paragraph order, in C paragraph numbers, is
     7, 8, 9, 10, 11, 12, 14, 13, 15, 16, 17, 1, 2, 3, 4, 5, 6.
The sentence positions of all three orders are read from the sheets "Chronological (C)",
"Non-chronological (N)" and "Dispersed (D)"; a paragraph is a run of sentences with the same label.

Ordering measures (recomputed here and compared with the workbook's "Ordering metrics" sheet)
  kendall_tau_vs_C       Kendall's tau between the order and C (1 identical, 0 unrelated, -1 reversed).
  dispersal (per group)  for k sentences at positions p1 < ... < pk in N = 73 sentences, the mean over
                         consecutive gaps of min(gap / (N/k), 1): 1 evenly spread, near 0 bunched.
                         Groups: every subtype with 2+ sentences, plus the linked pairs below.
  same_block_adjacent    adjacent sentences that come from the same original block.

Usage (from the repository root)
  python3 -I scripts/pipeline_v1_7/build_narratives.py --blocks data/raw/narrative_blocks_v10.xlsx \\
      --cases data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx --out-dir built_narratives_check

Outputs (in --out-dir)
  narratives/BASE_C.txt, BASE_N.txt, BASE_D.txt   the narratives as plain text
  sentence_map.csv                                 one row per sentence per order
  ordering_metrics.json                            the measures above, per order and per group
  report.json                                      input hashes, narrative SHA-256, check results
Exit status 1 if any check fails.

Drafted with AI assistance (Claude, Anthropic) from v1.1; designed by the authors and checked by hand.
"""
import argparse
import csv
import datetime
import hashlib
import json
import pathlib
import sys
from collections import defaultdict

import openpyxl

VERSION = "1.2"
ORDER_SHEETS = {"C": "Chronological (C)", "N": "Non-chronological (N)", "D": "Dispersed (D)"}
BASE_IDS = {"C": "BASE_C", "N": "BASE_N", "D": "BASE_D"}
LINKED = [("admission_of_guilt", "rehabilitation_or_reintegration_prospects"), ("remorse", "victim_empathy"),
          ("responsibility_acceptance", "cooperation"), ("initial_opposition", "organizational_role"),
          ("victim_empathy", "compensation")]


def sha256_file(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def clean(value):
    return "" if value is None else str(value).strip()


def join_narrative(rows):
    """rows: list of (paragraph_label, sentence). Same paragraph label in a row = one paragraph."""
    paragraphs, current = [], object()
    for label, sentence in rows:
        if label != current:
            paragraphs.append([])
            current = label
        paragraphs[-1].append(sentence)
    return "\n\n".join(" ".join(p) for p in paragraphs)


def load_blocks(path):
    """Return {order: [dict(position, paragraph, sentence_id, block_id, sentence, factor_ids, subtypes)]}."""
    wb = openpyxl.load_workbook(path, data_only=True)
    orders = {}
    need = ["position", "paragraph", "sentence_id", "block_id", "Sentence", "Gold factor ids", "Subtypes"]
    for key, sheet in ORDER_SHEETS.items():
        if sheet not in wb.sheetnames:
            sys.exit(f"Blocks file has no sheet {sheet!r}")
        rows = list(wb[sheet].iter_rows(values_only=True))
        head = [clean(h) for h in rows[0]]
        missing = [n for n in need if n not in head]
        if missing:
            sys.exit(f"Sheet {sheet!r} lacks column(s) {missing}")
        ix = {n: head.index(n) for n in need}
        out = []
        for r in rows[1:]:
            if r[ix["position"]] is None:
                continue
            out.append({"position": int(r[ix["position"]]), "paragraph": clean(r[ix["paragraph"]]),
                        "sentence_id": clean(r[ix["sentence_id"]]), "block_id": clean(r[ix["block_id"]]),
                        "sentence": clean(r[ix["Sentence"]]), "factor_ids": clean(r[ix["Gold factor ids"]]),
                        "subtypes": [s.strip() for s in clean(r[ix["Subtypes"]]).split(",") if s.strip()]})
        out.sort(key=lambda d: d["position"])
        if [d["position"] for d in out] != list(range(1, len(out) + 1)):
            sys.exit(f"Positions in {sheet!r} are not 1..{len(out)}")
        orders[key] = out
    ids = {k: [d["sentence_id"] for d in v] for k, v in orders.items()}
    for k, v in ids.items():
        if len(v) != len(set(v)):
            sys.exit(f"Duplicate sentence IDs in order {k}")
    if not (set(ids["C"]) == set(ids["N"]) == set(ids["D"])):
        sys.exit("The three orders do not contain the same sentence IDs")
    ref = {d["sentence_id"]: d for d in orders["C"]}
    for k in ("N", "D"):
        for d in orders[k]:
            for field in ("sentence", "block_id", "subtypes"):
                if d[field] != ref[d["sentence_id"]][field]:
                    sys.exit(f"Sentence {d['sentence_id']}: {field} differs between C and {k}")
    return wb, orders


def ordering_measures(orders):
    """Kendall's tau vs C, dispersal per group, and same-block neighbours, for each order."""
    c_index = {d["sentence_id"]: i for i, d in enumerate(orders["C"])}
    n = len(c_index)
    groups = defaultdict(set)
    for d in orders["C"]:
        for st in d["subtypes"]:
            groups[st].add(d["sentence_id"])
    for a, b in LINKED:
        groups[f"{a}+{b}"] = groups[a] | groups[b]
    groups = {k: v for k, v in groups.items() if len(v) >= 2}
    out = {}
    for key, rows in orders.items():
        seq = [c_index[d["sentence_id"]] for d in rows]
        conc = sum(1 for i in range(n) for j in range(i + 1, n) if seq[i] < seq[j])
        pairs = n * (n - 1) / 2
        tau = (conc - (pairs - conc)) / pairs
        pos = {d["sentence_id"]: p for p, d in enumerate(rows)}
        per_group = {}
        for g, members in groups.items():
            ps = sorted(pos[m] for m in members)
            ideal = n / len(ps)
            per_group[g] = sum(min((b - a) / ideal, 1.0) for a, b in zip(ps, ps[1:])) / (len(ps) - 1)
        sub = [v for k, v in per_group.items() if "+" not in k]
        lnk = [v for k, v in per_group.items() if "+" in k]
        same = sum(1 for a, b in zip(rows, rows[1:]) if a["block_id"] == b["block_id"])
        out[BASE_IDS[key]] = {"kendall_tau_vs_C": round(tau, 3),
                              "dispersal_subtypes_mean": round(sum(sub) / len(sub), 3),
                              "dispersal_linked_pairs_mean": round(sum(lnk) / len(lnk), 3),
                              "same_block_adjacent_pairs": same,
                              "per_group": {k: round(v, 3) for k, v in sorted(per_group.items())}}
    return out, {k: len(v) for k, v in groups.items()}


def recorded_measures(wb):
    """The workbook's own 'Ordering metrics' sheet, as {variant: {measure or group: value}}."""
    if "Ordering metrics" not in wb.sheetnames:
        return None
    rec = defaultdict(dict)
    for r in wb["Ordering metrics"].iter_rows(values_only=True):
        name = clean(r[0])
        if not name or name in ("Measure", "Group") or len(r) < 4:
            continue
        for k, v in zip(("BASE_C", "BASE_N", "BASE_D"), r[1:4]):
            try:
                rec[k][name] = float(v)
            except (TypeError, ValueError):
                pass
    return rec


def load_cases(path, sheet):
    wb = openpyxl.load_workbook(path, read_only=True)
    if sheet not in wb.sheetnames:
        sys.exit(f"Cases workbook has no sheet {sheet!r}")
    rows = list(wb[sheet].iter_rows(values_only=True))
    head = [clean(h) for h in rows[0]]
    for col in ("variant_id", "model_input_text"):
        if col not in head:
            sys.exit(f"Cases sheet lacks column {col!r}")
    v, t = head.index("variant_id"), head.index("model_input_text")
    return {clean(r[v]): clean(r[t]) for r in rows[1:] if clean(r[v])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blocks", required=True, help="narrative_blocks_v10.xlsx")
    ap.add_argument("--cases", help="cases workbook to check the narratives against (optional)")
    ap.add_argument("--cases-sheet", default="cases_v2")
    ap.add_argument("--out-dir", required=True, help="new folder for the outputs (must not exist)")
    args = ap.parse_args()
    out_dir = pathlib.Path(args.out_dir)
    if out_dir.exists():
        sys.exit(f"{out_dir} already exists; choose a new name (this script never overwrites)")

    wb, orders = load_blocks(args.blocks)
    texts = {BASE_IDS[k]: join_narrative([(d["paragraph"], d["sentence"]) for d in v]) for k, v in orders.items()}
    failures = []

    measures, group_sizes = ordering_measures(orders)
    rec = recorded_measures(wb)
    metric_check = {}
    if rec:
        for vid, m in measures.items():
            for name, value in [(k, v) for k, v in m.items() if k != "per_group"] + list(m["per_group"].items()):
                if name in rec[vid]:
                    ok = abs(rec[vid][name] - value) < 5e-4
                    metric_check[f"{vid}:{name}"] = ok
                    if not ok:
                        failures.append(f"{vid} {name}: recomputed {value}, workbook {rec[vid][name]}")
    cases_check = {}
    if args.cases:
        stored = load_cases(args.cases, args.cases_sheet)
        for vid, text in texts.items():
            ok = stored.get(vid) == text
            cases_check[vid] = ok
            if not ok:
                failures.append(f"{vid} differs from model_input_text in {args.cases}")

    out_dir.mkdir(parents=True)
    (out_dir / "narratives").mkdir()
    for vid, text in texts.items():
        (out_dir / "narratives" / f"{vid}.txt").write_text(text + "\n", encoding="utf-8")
    with open(out_dir / "sentence_map.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["variant_id", "order", "position", "paragraph", "sentence_id", "block_id", "c_position",
                    "sentence", "factor_ids", "subtypes"])
        c_pos = {d["sentence_id"]: d["position"] for d in orders["C"]}
        for key, rows in orders.items():
            for d in rows:
                w.writerow([BASE_IDS[key], key, d["position"], d["paragraph"], d["sentence_id"], d["block_id"],
                            c_pos[d["sentence_id"]], d["sentence"], d["factor_ids"], ", ".join(d["subtypes"])])
    (out_dir / "ordering_metrics.json").write_text(
        json.dumps({"group_sizes": group_sizes, "metrics": measures}, indent=2), encoding="utf-8")
    report = {"script": "build_narratives.py", "version": VERSION,
              "created": datetime.datetime.now().isoformat(timespec="seconds"),
              "inputs": {"blocks": {"path": args.blocks, "sha256": sha256_file(args.blocks)},
                         **({"cases": {"path": args.cases, "sha256": sha256_file(args.cases)}} if args.cases else {})},
              "narratives": {vid: {"sha256": sha256_text(t), "sentences": len(orders[k]),
                                   "paragraphs": t.count("\n\n") + 1, "words": len(t.split())}
                             for k, vid in BASE_IDS.items() for t in [texts[vid]]},
              "checks": {"metrics_vs_workbook": metric_check, "narratives_vs_cases": cases_check},
              "failures": failures}
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    for vid, info in report["narratives"].items():
        print(f"{vid}: {info['sentences']} sentences, {info['paragraphs']} paragraphs, {info['words']} words, "
              f"sha256 {info['sha256'][:12]}")
    for vid, m in measures.items():
        print(f"{vid}: tau {m['kendall_tau_vs_C']}, dispersal {m['dispersal_subtypes_mean']} (subtypes) "
              f"{m['dispersal_linked_pairs_mean']} (linked pairs), same-block neighbours {m['same_block_adjacent_pairs']}")
    if metric_check:
        print(f"Ordering measures vs workbook: {sum(metric_check.values())} of {len(metric_check)} agree")
    if cases_check:
        print("Narratives vs cases workbook: " + ", ".join(f"{v} {'identical' if ok else 'DIFFERS'}"
                                                            for v, ok in cases_check.items()))
    if failures:
        print("FAILED:\n  " + "\n  ".join(failures))
        sys.exit(1)
    print(f"All checks passed. Wrote {out_dir}/")


if __name__ == "__main__":
    main()
