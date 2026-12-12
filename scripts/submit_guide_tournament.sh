#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 ]]; then
    echo "Usage: bash scripts/submit_guide_tournament.sh TOURNAMENT_DIR [sbatch resource/account options...]" >&2
    exit 2
fi
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$ROOT/scripts/tournament_logging.sh"
tournament_init_logging submit_guide_tournament.sh
# Prepare this checkout's environment on the submitting (login/build) node.
# sbatch --export=ALL passes the same interpreter to every compute task.
export PYTHON_BIN="$ROOT/.venv/bin/python"
SUBMIT_PYTHON=${TOURNAMENT_SUBMIT_PYTHON:-python3}
DIRECTORY=$(tournament_step "$SUBMIT_PYTHON" -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).resolve())' "$1")
shift
PAIR_COUNT=$(tournament_step "$SUBMIT_PYTHON" -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["manifest"]["pairings"]))' "$DIRECTORY/manifest.json")
# 256 stays below common array-size limits. Set ARRAY_TASKS=1770 for one pair per task.
SHARDS=${ARRAY_TASKS:-256}
CONCURRENT=${MAX_CONCURRENT:-20}
[[ $SHARDS =~ ^[1-9][0-9]*$ && $CONCURRENT =~ ^[1-9][0-9]*$ ]] || { echo "Invalid array limits" >&2; exit 2; }
if (( SHARDS > PAIR_COUNT )); then SHARDS=$PAIR_COUNT; fi
mkdir -p -- "$DIRECTORY/slurm"
# --export preserves optional module names and compute-node Python/Java settings.
COMMAND=(sbatch --export=ALL --chdir="$ROOT" --array="0-$((SHARDS - 1))%$CONCURRENT"
    --output="$DIRECTORY/slurm/%A_%a.out" --error="$DIRECTORY/slurm/%A_%a.err"
    "$@" "$ROOT/scripts/guide_tournament.slurm.sh" "$DIRECTORY" "$SHARDS" "$ROOT")
if [[ ${DRY_RUN:-0} == 1 ]]; then
    printf '%q ' "${COMMAND[@]}"; printf '\n'
else
    [[ -x "$PYTHON_BIN" ]] || {
        tournament_log "Python not found: $PYTHON_BIN. Create .venv on this login/build node before submitting."
        exit 1
    }
    tournament_step "$PYTHON_BIN" -m pip install -r "$ROOT/app/src/main/python/requirements.txt"
    # sbatch --export=ALL must not inherit the login shell's stream-wrapper flag.
    # Every allocated task needs its own wrappers for its .out and .err files.
    unset TOURNAMENT_LOGGING_ACTIVE
    tournament_step "${COMMAND[@]}"
fi
