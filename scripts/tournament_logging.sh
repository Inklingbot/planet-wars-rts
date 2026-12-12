#!/usr/bin/env bash
# Shared by the tournament launchers. Keep diagnostics off captured stdout.
tournament_prefix_stream() {
    local stream=$1 line
    while IFS= read -r line || [[ -n $line ]]; do
        printf '[%(%Y-%m-%dT%H:%M:%S%z)T] [+%ss] [job=%s task=%s] [%s] %s\n' \
            -1 "$SECONDS" "${SLURM_JOB_ID:-local}" "${SLURM_ARRAY_TASK_ID:-local}" "$stream" "$line"
    done
}

tournament_log() {
    printf '[%s] %s\n' "$TOURNAMENT_LOG_SCRIPT" "$*" >&2
}

tournament_init_logging() {
    TOURNAMENT_LOG_SCRIPT=$1
    # The outermost launcher timestamps both streams; exec'd scripts inherit it.
    # Do not merge stderr into stdout: setup captures stdout as the Python path.
    if [[ ${TOURNAMENT_LOGGING_ACTIVE:-0} != 1 ]]; then
        export TOURNAMENT_LOGGING_ACTIVE=1
        exec > >(tournament_prefix_stream stdout) 2> >(tournament_prefix_stream stderr >&2)
    fi
    export PYTHONUNBUFFERED=1
    trap 'tournament_log "EXIT status=$? elapsed=${SECONDS}s"' EXIT
    tournament_log "ENTER source=${BASH_SOURCE[1]:-$0} cwd=$PWD host=$(hostname)"
}

tournament_step() {
    local command_text started=$SECONDS status=0
    printf -v command_text '%q ' "$@"
    tournament_log "START $command_text"
    "$@" || status=$?
    tournament_log "END status=$status elapsed=$((SECONDS - started))s $command_text"
    return "$status"
}

tournament_exec() {
    local command_text
    printf -v command_text '%q ' "$@"
    tournament_log "EXEC (replacing shell) $command_text"
    # Preserve the process ID so Slurm signals reach the Python supervisor.
    exec "$@"
}
