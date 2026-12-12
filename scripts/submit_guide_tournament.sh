#!/bin/bash


set -euo pipefail
export PYTHON_BIN=/home/tesplin3/groups/grp_arg_codenames/nobackup/archive/planet-wars/planet-wars-rts/.venv/bin/python
source .venv/bin/activate
GRADLE_USER_HOME="$HOME/guide-gradle-seed"
bash gradlew :app:shadowJar
if [[ $# -lt 1 ]]; then
    echo "Usage: bash scripts/submit_guide_tournament.sh TOURNAMENT_DIR [sbatch resource/account options...]" >&2
    exit 2
fi
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
PYTHON_BIN=${PYTHON_BIN:-python3}
DIRECTORY=$("$PYTHON_BIN" -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).resolve())' "$1")
shift
PAIR_COUNT=$("$PYTHON_BIN" -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["manifest"]["pairings"]))' "$DIRECTORY/manifest.json")
# 256 stays below common array-size limits. Set ARRAY_TASKS=1770 for one pair per task.
SHARDS=${ARRAY_TASKS:-256}
CONCURRENT=${MAX_CONCURRENT:-20}
[[ $SHARDS =~ ^[1-9][0-9]*$ && $CONCURRENT =~ ^[1-9][0-9]*$ ]] || { echo "Invalid array limits" >&2; exit 2; }
if (( SHARDS > PAIR_COUNT )); then SHARDS=$PAIR_COUNT; fi
mkdir -p -- "$DIRECTORY/slurm"
# --export preserves optional PYTHON_BIN, JAVA_BIN and TOURNAMENT_ENV settings.
COMMAND=(sbatch --export=ALL --chdir="$ROOT" --array="0-$((SHARDS - 1))%$CONCURRENT"
    --output="$DIRECTORY/slurm/%A_%a.out" --error="$DIRECTORY/slurm/%A_%a.err"
    "$@" "$ROOT/scripts/guide_tournament.slurm.sh" "$DIRECTORY" "$SHARDS")
if [[ ${DRY_RUN:-0} == 1 ]]; then printf '%q ' "${COMMAND[@]}"; printf '\n'; else "${COMMAND[@]}"; fi
