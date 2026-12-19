#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 ]]; then
    echo "Usage: bash scripts/submit_guide_tournament.sh TOURNAMENT_DIR [sbatch resource/account options...]" >&2
    exit 2
fi
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$ROOT/scripts/tournament_logging.sh"
# Keep login-node setup quiet. Use a regular file rather than asynchronous
# stream readers so nothing prints after the shell prompt returns.
TOURNAMENT_LOG_SCRIPT=submit_guide_tournament.sh
SUBMIT_LOG=$(mktemp)
exec 3>&1 4>&2
submission_finish() {
    local status=$1
    if (( status != 0 )); then
        printf 'Tournament submission failed (exit %s):\n' "$status" >&4
        cat -- "$SUBMIT_LOG" >&4
    fi
    rm -f -- "$SUBMIT_LOG"
}
trap 'submission_finish "$?"' EXIT
exec > "$SUBMIT_LOG" 2>&1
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
    printf '%q ' "${COMMAND[@]}" >&3; printf '\n' >&3
else
    [[ -x "$PYTHON_BIN" ]] || {
        tournament_log "Python not found: $PYTHON_BIN. Create .venv on this login/build node before submitting."
        exit 1
    }
    tournament_step "$PYTHON_BIN" -m pip install -r "$ROOT/app/src/main/python/requirements.txt"
    # Gradle resolves/downloads/extracts Java once on the login node. This task
    # does not compile anything or modify the frozen tournament JAR.
    if [[ -z "${JAVA_BIN:-}" ]]; then
        tournament_step bash "$ROOT/gradlew" -p "$ROOT" --console=plain :app:writeTournamentJavaLauncher
        IFS= read -r JAVA_BIN < "$ROOT/build/tournament-java.txt"
        [[ -x "$JAVA_BIN" ]] || { tournament_log "Gradle returned an unusable Java executable: $JAVA_BIN"; exit 1; }
        export JAVA_BIN
    fi
    tournament_log "SETUP exporting java=$JAVA_BIN"
    # sbatch --export=ALL must not inherit the login shell's stream-wrapper flag.
    # Every allocated task needs its own wrappers for its .out and .err files.
    unset TOURNAMENT_LOGGING_ACTIVE
    SUBMISSION=$(tournament_step "${COMMAND[@]}")
    printf '%s\n' "$SUBMISSION" >&3
fi
