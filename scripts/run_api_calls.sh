#!/bin/bash
# run_api_calls.sh (2026-12-05): make every API call of the study, for both conditions and all nine models:
# extraction prompt v0.15 (hybrid condition) and direct prompt v1.2 (direct condition), narratives BASE_C, BASE_N
# and BASE_D, 3 replicates each. Raw answers go to runs_api/<model>_extraction_v0_15 and runs_api/<model>_direct_v1_2.
#
# Usage, from anywhere:   bash scripts/run_api_calls.sh --dry-run    (lists the calls; sends nothing; needs no keys)
#                         bash scripts/run_api_calls.sh              (sends the calls; COSTS MONEY)
# Calls that already have an answer are skipped, so with the answers shipped in this repository a real run sends
# nothing. To repeat the study, copy the repository and delete (or rename) the runs_api folders you want to redo.
#
# API keys: put OPENAI_API_KEY and GEMINI_API_KEY in a file named .env at the repository root (it is git-ignored).
# The script loads it without printing it. Model settings are in configs/api_models_*.json.
# Python: set PYTHON to the interpreter of an environment with the repository's requirements (default: python).
#
# Gemini: the five Gemini configs (configs/api_models_<model>.json, model key "gemini") were used on a co-author's
# machine and are not yet in this repository. Their Gemini calls are skipped, with a message, until the files exist.
# The direct condition was run for Gemini 4 Argon only.
#
# Replaces the dated run scripts used during the study (run_gpt54_replicates.sh, run_gpt54_medium.sh,
# run_direct_v1_2_gpt54.sh, run_overnight_2026-11-23.sh), which made the same calls in several batches.
# Drafted with AI assistance (Claude, Anthropic); designed by the authors and checked by hand.
set -u
cd "$(dirname "$0")/.." || exit 1
PY=${PYTHON:-python}
DRY=""
[ "${1:-}" = "--dry-run" ] && DRY="--dry-run"
if [ -z "$DRY" ] && [ -f .env ]; then set -a; . ./.env; set +a; fi
R=scripts/pipeline_v1_7/run_api_extraction.py
EX=formatted_prompts/extraction_v0_15_base
DI=formatted_prompts/direct_v1_2_base
call() {  # prompt-run config model-key out-dir
  echo "== $4"
  "$PY" -I "$R" --formatted-run "$1" --config "$2" --models "$3" --out-dir "$4" --replicates 3 $DRY
}

# GPT models (OpenAI)
for M in gpt54 gpt54med sol astra; do
  case $M in gpt54) CFG=configs/api_models_gpt54.json ;; gpt54med) CFG=configs/api_models_gpt54_medium.json ;;
             *) CFG=configs/api_models_gpt62.json ;; esac
  call $EX $CFG $M runs_api/${M}_extraction_v0_15
  call $DI $CFG $M runs_api/${M}_direct_v1_2
done

# Gemini models (Google): gemini = Gemini 3.6 Flash (requested as gemini-3.5-flash; the API served 3.6)
for M in gemini gemini38med gemini4neonmed gemini4argonmed gemini4hydrogenmed; do
  CFG=configs/api_models_${M}.json
  if [ ! -f "$CFG" ]; then echo "== $M: skipped, $CFG is not in the repository yet"; continue; fi
  call $EX $CFG gemini runs_api/${M}_extraction_v0_15
  [ $M = gemini4argonmed ] && call $DI $CFG gemini runs_api/${M}_direct_v1_2
done
echo "== done"
