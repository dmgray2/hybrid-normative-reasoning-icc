#!/bin/bash
# rescore_all.sh (2026-12-05): recompute every result of the study from the saved raw answers, with no API calls,
# and compare each output file with the one saved in this repository.
#   1. validate_extractions.py  checks each extraction answer (JSON, schema, quotations)    -> validation/
#   2. run_hybrid_rules.py      runs the rule notebook v2.12 on each model's extractions     -> hybrid/
#   3. score_classifications.py scores the hybrid and direct findings against the gold       -> classification/
# Outputs go to a NEW folder (default rescored_<date>_<time>); the saved results are never touched.
#
# Usage, from anywhere:   bash scripts/rescore_all.sh [OUT_DIR]
# Python: set PYTHON to the interpreter of an environment with the repository's requirements (default: python).
# Exit status 0 if every recomputed file is identical to the saved one (run_metadata.json is skipped, because it
# records the run time and absolute paths), 1 otherwise. Takes several minutes (the rule notebook runs 9 times).
#
# Replaces the dated scoring steps used during the study (in run_overnight_2026-11-23.sh, run_gpt54_medium.sh and
# score_gemini_2026-11-28.sh). Drafted with AI assistance (Claude, Anthropic); designed by the authors and checked by hand.
set -u
cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-python}
OUT=${1:-rescored_$(date +%Y-%m-%d_%H%M)}
[ -e "$OUT" ] && { echo "STOP: $OUT already exists; give a new folder name"; exit 1; }
S=scripts/pipeline_v1_7
CASES=data/raw/cases_pilot_variant_ids_revised_v0_5_4.xlsx
GOLD=annotations/draft/al_mahdi_master_gold_v0_5_21.xlsx
NB=notebooks/mitigation_pipeline_2_12_gold_v0_5_21.ipynb
SCH=extraction_kit_v0_9/schemas/extraction_schema_v0_9.json
DSCH=extraction_kit_v0_9/schemas/direct_assessment_schema_v1_2.json
SCORE=(--variant-gold $GOLD --cases $CASES --same-reference BASE_N,BASE_D --judgment-rows $S/judgment_rows_v1.json)
mkdir -p "$OUT/validation" "$OUT/hybrid" "$OUT/classification" "$OUT/logs"
FAIL=0
for M in gpt54 gpt54med sol astra gemini gemini38med gemini4neonmed gemini4argonmed gemini4hydrogenmed; do
  case $M in gemini*) KEY=gemini ;; *) KEY=$M ;; esac   # model folder name inside runs_api/<run>/<variant>/
  echo "== $M"
  V=$OUT/validation/${M}_extraction_v0_15; H=$OUT/hybrid/${M}_v0_15_3reps_v2_12
  "$PY" -I $S/validate_extractions.py --results runs_api/${M}_extraction_v0_15 --cases $CASES --schema $SCH \
    --out-dir $V > $OUT/logs/${M}_validate.log 2>&1 || { echo "   validation FAILED (see logs)"; FAIL=1; }
  "$PY" -I $S/run_hybrid_rules.py --notebook $NB --results runs_api/${M}_extraction_v0_15 --cases $CASES \
    --aliases $S/aliases_v1_3.json --out-dir $H > $OUT/logs/${M}_hybrid.log 2>&1 || { echo "   rules FAILED (see logs)"; FAIL=1; }
  "$PY" -I $S/score_classifications.py "${SCORE[@]}" --predictions-csv $H/predictions.csv --answers-csv $H/answers.csv \
    --model $KEY --out-dir $OUT/classification/${M}_hybrid_v0_15_3reps_s15 > $OUT/logs/${M}_score_hybrid.log 2>&1 \
    || { echo "   hybrid scoring FAILED (see logs)"; FAIL=1; }
  if [ -d runs_api/${M}_direct_v1_2 ]; then
    "$PY" -I $S/score_classifications.py "${SCORE[@]}" --direct-results runs_api/${M}_direct_v1_2 --schema $DSCH \
      --model $KEY --out-dir $OUT/classification/${M}_direct_v1_2_3reps_s15 > $OUT/logs/${M}_score_direct.log 2>&1 \
      || { echo "   direct scoring FAILED (see logs)"; FAIL=1; }
  fi
done

echo "== comparing with the saved results"
# Files are compared byte for byte, with two exceptions: run_metadata.json is skipped (run time, absolute paths), and
# in scoring_metadata*.json the two fields that record input paths (predictions, answers_csv) are ignored; every
# other field must match. Empty folders (the validator's "repaired" folder when nothing was repaired) are not
# compared, because git does not store empty folders.
"$PY" -I - "$OUT" <<'EOF'
import filecmp, json, pathlib, sys
out = pathlib.Path(sys.argv[1])
def saved(rel):
    p = rel.parts
    if p[0] == "validation" and p[1].split("_")[0] in ("gpt54", "gpt54med", "sol", "astra", "gemini4neonmed"):
        return pathlib.Path("validation", p[1] + "_3reps", *p[2:])
    if p[0] == "classification" and p[1] == "astra_direct_v1_2_3reps_full_s15".replace("_full", ""):
        return pathlib.Path("classification", "astra_direct_v1_2_3reps_full_s15", *p[2:])
    return rel
same = diff = 0
for f in sorted(out.rglob("*")):
    rel = f.relative_to(out)
    if not f.is_file() or rel.parts[0] == "logs" or f.name == "run_metadata.json":
        continue
    ref = saved(rel)
    if f.name.startswith("scoring_metadata") and f.suffix == ".json" and ref.exists():
        a, b = json.loads(f.read_text()), json.loads(ref.read_text())
        for k in ("predictions", "answers_csv"):
            a.pop(k, None); b.pop(k, None)
        ok = a == b
    else:
        ok = ref.exists() and filecmp.cmp(f, ref, shallow=False)
    if ok:
        same += 1
    else:
        diff += 1
        print(f"   DIFFERS: {rel} (saved: {ref})")
print(f"   {same} files identical to the saved results, {diff} different")
sys.exit(1 if diff else 0)
EOF
CMP=$?
[ $CMP -eq 0 ] && [ $FAIL -eq 0 ] && { echo "== all results reproduced; outputs in $OUT"; exit 0; }
echo "== NOT all results reproduced; outputs and logs in $OUT"; exit 1
