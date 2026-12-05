"""
make_dispersed_order.py  (v1.0, 2026-12-05)

Regenerate the dispersed sentence order (BASE_D) by the simulated annealing that produced it on 2026-11-08,
and check the result against the order recorded in narrative_blocks_v10.xlsx. Reads only; writes a NEW folder.

REQUIRES PYTHON 3.12 OR LATER. Python 3.12 changed the built-in sum() for floats (compensated summation).
The annealing accepts a swap when the new cost is <= the current cost, so last-digit differences in the cost
change which swaps are accepted, and the run takes a different path. The recorded order was produced under
Python 3.12+; under 3.11 the same code finds a different (equally dispersed) order. Checked 2026-12-05:
Python 3.14.4 reproduces the recorded order exactly; Python 3.11.17 does not.

What the annealing does (code from the 2026-11-08 build script, sections 2 and 5, unchanged)
  * Sentences are indexed in chronological (C) order, 73 in all.
  * Groups to spread out: every gold subtype that has 2+ sentences, plus five linked pairs of subtypes the rules
    consider together (admission of guilt + reintegration prospects, remorse + victim empathy, responsibility
    acceptance + cooperation, initial opposition + organizational role, victim empathy + compensation).
  * Cost of an order = for each group and each consecutive gap between its sentences,
    (shortfall of the gap below the ideal gap N/k, divided by N/k) squared; plus 5 for every pair of adjacent
    sentences from the same original block.
  * Start from a random shuffle (seed 20261108); 120,000 random swaps; a swap is kept if it does not raise the
    cost, or with probability exp(-increase / T), where T falls linearly from 2 to 0.001; the best order seen
    is returned.
The subtypes and blocks of each sentence are read from the "Chronological (C)" sheet, which the 2026-11-08
script wrote from gold v0.5.15; they are the tags the annealing used (the current gold is not needed).

Usage (from the repository root; Python 3.12+ with openpyxl)
  python3 -I scripts/pipeline_v1_7/make_dispersed_order.py --blocks data/raw/narrative_blocks_v10.xlsx \\
      --out-dir dispersed_order_check
Outputs: dispersed_order.csv (position, sentence_id, C position) and report.json. Exit status 1 if the
regenerated order differs from the recorded one.

The annealing code was written with AI assistance (Claude, Anthropic) on 2026-11-08; this wrapper was drafted
with AI assistance on 2026-12-05. Both were designed by the authors and checked by hand.
"""
import argparse
import csv
import json
import math
import pathlib
import random
import sys
from collections import defaultdict

import openpyxl

VERSION = "1.0"
SEED, STEPS, T0, SAME_BLOCK_PENALTY = 20261108, 120000, 2.0, 5.0
LINKED = [("admission_of_guilt", "rehabilitation_or_reintegration_prospects"), ("remorse", "victim_empathy"),
          ("responsibility_acceptance", "cooperation"), ("initial_opposition", "organizational_role"),
          ("victim_empathy", "compensation")]


def read_sheet(wb, name):
    rows = list(wb[name].iter_rows(values_only=True))
    head = [str(h).strip() if h is not None else "" for h in rows[0]]
    out = [dict(zip(head, r)) for r in rows[1:] if r[0] is not None]
    return sorted(out, key=lambda r: int(r["position"]))


def anneal(sentences):
    """Sections 2 (groups) and 5 (annealing) of the 2026-11-08 script. sentences: dicts with block, subtypes."""
    n_s = len(sentences)
    groups = defaultdict(set)
    for i, s in enumerate(sentences):
        for st in s["subtypes"]:
            groups[st].add(i)
    for a, b in LINKED:
        groups[f"{a}+{b}"] = groups[a] | groups[b]
    groups = {k: sorted(v) for k, v in groups.items() if len(v) >= 2}

    def same_block_adjacent(order):
        return sum(1 for a, b in zip(order, order[1:]) if sentences[a]["block"] == sentences[b]["block"])

    def cost(order):
        pos = {idx: p for p, idx in enumerate(order)}
        c = 0.0
        for k, members in groups.items():
            ps = sorted(pos[m] for m in members)
            ideal = n_s / len(ps)
            c += sum((max(0.0, ideal - (b - a)) / ideal) ** 2 for a, b in zip(ps, ps[1:]))
        c += SAME_BLOCK_PENALTY * same_block_adjacent(order)
        return c

    rng = random.Random(SEED)
    order = list(range(n_s))
    rng.shuffle(order)
    cur = cost(order)
    best, best_cost = order[:], cur
    T = T0
    for t in range(STEPS):
        i, j = rng.randrange(n_s), rng.randrange(n_s)
        if i == j:
            continue
        order[i], order[j] = order[j], order[i]
        new = cost(order)
        if new <= cur or rng.random() < math.exp((cur - new) / max(T, 1e-6)):
            cur = new
            if cur < best_cost:
                best, best_cost = order[:], cur
        else:
            order[i], order[j] = order[j], order[i]
        T = T0 * (1 - t / STEPS) + 1e-3
    return best, best_cost, cost, groups


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--blocks", required=True, help="narrative_blocks_v10.xlsx")
    ap.add_argument("--out-dir", required=True, help="new folder for the outputs (must not exist)")
    args = ap.parse_args()
    out_dir = pathlib.Path(args.out_dir)
    if out_dir.exists():
        sys.exit(f"{out_dir} already exists; choose a new name (this script never overwrites)")
    if sys.version_info < (3, 12):
        print(f"WARNING: Python {sys.version.split()[0]}. The recorded order needs Python 3.12+ (see the header); "
              "this run will produce a different order.")

    wb = openpyxl.load_workbook(args.blocks, data_only=True)
    c_rows, d_rows = read_sheet(wb, "Chronological (C)"), read_sheet(wb, "Dispersed (D)")
    sentences = [{"sentence_id": str(r["sentence_id"]), "block": str(r["block_id"]),
                  "subtypes": [s.strip() for s in str(r["Subtypes"] or "").split(",") if s.strip()]} for r in c_rows]
    index = {s["sentence_id"]: i for i, s in enumerate(sentences)}
    recorded = [index[str(r["sentence_id"])] for r in d_rows]

    best, best_cost, cost, groups = anneal(sentences)
    match = best == recorded
    out_dir.mkdir(parents=True)
    with open(out_dir / "dispersed_order.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["position", "sentence_id", "c_position", "recorded_sentence_id"])
        for p, (i, r) in enumerate(zip(best, recorded), start=1):
            w.writerow([p, sentences[i]["sentence_id"], i + 1, sentences[r]["sentence_id"]])
    report = {"script": "make_dispersed_order.py", "version": VERSION, "python": sys.version.split()[0],
              "seed": SEED, "steps": STEPS, "sentences": len(sentences), "groups": {k: len(v) for k, v in groups.items()},
              "cost_regenerated": round(best_cost, 6), "cost_recorded": round(cost(recorded), 6),
              "matches_recorded_order": match,
              "positions_differing": sum(1 for a, b in zip(best, recorded) if a != b)}
    (out_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Python {report['python']}: {len(sentences)} sentences, {len(groups)} groups, "
          f"cost {report['cost_regenerated']} (recorded order {report['cost_recorded']})")
    if not match:
        print(f"Regenerated order DIFFERS from the recorded D order at {report['positions_differing']} positions.")
        sys.exit(1)
    print("Regenerated order matches the recorded D order exactly.")


if __name__ == "__main__":
    main()
