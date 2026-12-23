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
SUBMIT_LOG_DIR="$ROOT/build/submission-logs"
mkdir -p -- "$SUBMIT_LOG_DIR"
SUBMIT_LOG=$(mktemp "$SUBMIT_LOG_DIR/submit.XXXXXXXX.log")
exec 3>&1 4>&2
submission_finish() {
    local status=$1
    if (( status != 0 )); then
        printf 'Tournament submission failed (exit %s):\n' "$status" >&4
        cat -- "$SUBMIT_LOG" >&4
        printf 'Submission log: %s\n' "$SUBMIT_LOG" >&4
        if [[ -n "${ARRAY_JOB_ID:-}" && -z "${MERGE_JOB_ID:-}" ]]; then
            printf 'Tournament array %s is already queued; automatic merge submission did not complete. Do not resubmit the array just to retry the merge.\n' "$ARRAY_JOB_ID" >&4
        fi
    fi
}
trap 'submission_finish "$?"' EXIT
exec > "$SUBMIT_LOG" 2>&1
printf 'Submission started: %s pid=%s\n' "$(date -Is)" "$$"
# Prepare this checkout's environment on the submitting (login/build) node.
# sbatch --export=ALL passes the same interpreter to every compute task.
export PYTHON_BIN="$ROOT/.venv/bin/python"
SUBMIT_PYTHON=${TOURNAMENT_SUBMIT_PYTHON:-python3}
DIRECTORY=$(tournament_step "$SUBMIT_PYTHON" -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).resolve())' "$1")
shift
WORK_COUNT=$(tournament_step "$SUBMIT_PYTHON" -c 'import json,sys; m=json.load(open(sys.argv[1]))["manifest"]; print(len(m["pairings"])*(len(m["seeds"]) if m.get("settings",{}).get("shardUnit")=="map" else 1))' "$DIRECTORY/manifest.json")
# 256 stays below common array-size limits. Set ARRAY_TASKS=1770 for one pair per task.
SHARDS=${ARRAY_TASKS:-256}
CONCURRENT=${MAX_CONCURRENT:-20}
[[ $SHARDS =~ ^[1-9][0-9]*$ && $CONCURRENT =~ ^[1-9][0-9]*$ ]] || { echo "Invalid array limits" >&2; exit 2; }
if (( SHARDS > WORK_COUNT )); then SHARDS=$WORK_COUNT; fi
mkdir -p -- "$DIRECTORY/slurm"
# --export preserves optional module names and compute-node Python/Java settings.
COMMAND=(sbatch --parsable --export=ALL --chdir="$ROOT" --array="0-$((SHARDS - 1))%$CONCURRENT"
    --output="$DIRECTORY/slurm/%A_%a.out" --error="$DIRECTORY/slurm/%A_%a.err"
    "$@" "$ROOT/scripts/guide_tournament.slurm.sh" "$DIRECTORY" "$SHARDS" "$ROOT")
merge_command() {
    MERGE_COMMAND=(sbatch --parsable --export=ALL --chdir="$ROOT" "$@"
        --dependency="afterany:$MERGE_DEPENDENCY" --job-name=guide-tournament-merge
        --output="$DIRECTORY/slurm/merge-%j.out" --error="$DIRECTORY/slurm/merge-%j.err"
        "$ROOT/scripts/merge_guide_tournament.slurm.sh" "$DIRECTORY" "$ROOT")
}
# sbatch --parsable may include a cluster name after a semicolon.
submission_id() {
    if [[ $1 =~ ^([0-9]+)(\;[^[:space:]]+)?$ ]]; then
        printf '%s\n' "${BASH_REMATCH[1]}"
    else
        printf 'Unexpected sbatch job ID: %s\n' "$1" >&2
        return 1
    fi
}
if [[ ${DRY_RUN:-0} == 1 ]]; then
    printf '%q ' "${COMMAND[@]}" >&3; printf '\n' >&3
    MERGE_DEPENDENCY=ARRAY_JOB_ID
    merge_command "$@"
    printf '%q ' "${MERGE_COMMAND[@]}" >&3; printf '\n' >&3
else
    [[ -x "$PYTHON_BIN" ]] || {
        tournament_log "Python not found: $PYTHON_BIN. Create .venv on this login/build node before submitting."
        exit 1
    }
    tournament_step "$PYTHON_BIN" -m pip --disable-pip-version-check install --no-input -r "$ROOT/app/src/main/python/requirements.txt" < /dev/null
    # Gradle resolves/downloads/extracts Java once on the login node. This task
    # does not compile anything or modify the frozen tournament JAR.
    if [[ -z "${JAVA_BIN:-}" ]]; then
        tournament_step bash "$ROOT/gradlew" -p "$ROOT" --console=plain :app:writeTournamentJavaLauncher < /dev/null
        IFS= read -r JAVA_BIN < "$ROOT/build/tournament-java.txt"
        [[ -x "$JAVA_BIN" ]] || { tournament_log "Gradle returned an unusable Java executable: $JAVA_BIN"; exit 1; }
        export JAVA_BIN
    fi
    tournament_log "SETUP exporting java=$JAVA_BIN"
    # sbatch --export=ALL must not inherit the login shell's stream-wrapper flag.
    # Every allocated task needs its own wrappers for its .out and .err files.
    unset TOURNAMENT_LOGGING_ACTIVE
    SUBMISSION=$(tournament_step "${COMMAND[@]}")
    printf '%s\n' "$SUBMISSION"
    ARRAY_JOB_ID=$(submission_id "$SUBMISSION")
    printf 'Submitted batch job %s (tournament array)\n' "$ARRAY_JOB_ID" >&3
    MERGE_DEPENDENCY=$ARRAY_JOB_ID
    merge_command "$@"
    MERGE_SUBMISSION=$(tournament_step "${MERGE_COMMAND[@]}")
    MERGE_JOB_ID=$(submission_id "$MERGE_SUBMISSION")
    printf 'Submitted batch job %s (merge after array %s)\n' "$MERGE_JOB_ID" "$ARRAY_JOB_ID" >&3
fi
