#!/usr/bin/env bash
# Mock the compute-node tools: no allocation, package installation, or games.
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../.." && pwd)
TEMP_PARENT=$(cd -- "${TMPDIR:-/tmp}" && pwd -P)
TEMP_ROOT=$(mktemp -d "$TEMP_PARENT/guide-tournament-logging.XXXXXXXX")
cleanup() {
    # Only remove the resolved temporary fixture directory created above.
    local resolved
    resolved=$(cd -- "$TEMP_ROOT" && pwd -P)
    [[ $resolved == "$TEMP_PARENT"/guide-tournament-logging.* ]] || return 1
    rm -rf -- "$resolved"
}
trap cleanup EXIT
mkdir -p "$TEMP_ROOT/scripts" "$TEMP_ROOT/venv/bin"
cp "$ROOT/scripts/"{run_guide_tournament,submit_guide_tournament,tournament_logging}.sh "$TEMP_ROOT/scripts/"
cat > "$TEMP_ROOT/base-python" <<'EOF'
#!/usr/bin/env bash
[[ $1 == -u && $2 == "$TEST_ROOT/tools/setup_tournament_env.py" ]] || exit 90
printf 'mock environment setup\n' >&2
[[ ${TEST_SETUP_EXIT:-0} == 0 ]] || exit "$TEST_SETUP_EXIT"
printf '%s\n' "$TEST_ROOT/venv/bin/python"
EOF
cat > "$TEMP_ROOT/java" <<'EOF'
#!/usr/bin/env bash
printf 'mock Java 21\n' >&2
EOF
cat > "$TEMP_ROOT/venv/bin/python" <<'EOF'
#!/usr/bin/env bash
[[ $1 == -u && $2 == "$TEST_ROOT/tools/guide_tournament.py" && $3 == run ]] || exit 91
[[ $VIRTUAL_ENV == "$TEST_ROOT/venv" && $PYTHONUNBUFFERED == 1 ]] || exit 92
printf 'mock game result\n'
printf 'mock worker diagnostic\n' >&2
exit "${TEST_WORKER_EXIT:-0}"
EOF
chmod +x "$TEMP_ROOT/base-python" "$TEMP_ROOT/java" "$TEMP_ROOT/venv/bin/python"
export TEST_ROOT="$TEMP_ROOT" SLURM_JOB_ID=123 SLURM_ARRAY_TASK_ID=2
export TOURNAMENT_BASE_PYTHON="$TEMP_ROOT/base-python" JAVA_BIN="$TEMP_ROOT/java"
unset TOURNAMENT_LOGGING_ACTIVE

bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/success.out" 2> "$TEMP_ROOT/success.err"
# Wait for stream readers: they may be scheduled after the launcher exits.
await_log() {
    local attempt
    for attempt in {1..100}; do
        if grep -q "$2" "$1"; then return 0; fi
        sleep 0.05
    done
    cat "$1" >&2
    return 1
}
await_log "$TEMP_ROOT/success.out" 'mock game result'
await_log "$TEMP_ROOT/success.err" 'mock worker diagnostic'
grep -Eq '^\[[0-9]{4}-[0-9]{2}-[0-9]{2}T[^]]+\] \[\+[0-9]+s\] \[job=123 task=2\] \[stdout\] mock game result$' "$TEMP_ROOT/success.out"
grep -q '\[stderr\] \[guide_tournament.slurm.sh\] ENTER' "$TEMP_ROOT/success.err"
grep -q '\[guide_tournament.slurm.sh\] START .*base-python -u .*setup_tournament_env.py' "$TEMP_ROOT/success.err"
grep -q '\[guide_tournament.slurm.sh\] END status=0 elapsed=[0-9]*s' "$TEMP_ROOT/success.err"
grep -q '\[run_guide_tournament.sh\] ENTER' "$TEMP_ROOT/success.err"
grep -q '\[run_guide_tournament.sh\] EXEC .*python -u .*guide_tournament.py run' "$TEMP_ROOT/success.err"
! grep -q 'START\|mock environment setup' "$TEMP_ROOT/success.out"

status=0
TEST_SETUP_EXIT=17 bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/failure.out" 2> "$TEMP_ROOT/failure.err" || status=$?
[[ $status == 17 ]]
await_log "$TEMP_ROOT/failure.err" 'EXIT status=17'
grep -q 'END status=17' "$TEMP_ROOT/failure.err"
! grep -q 'run_guide_tournament.sh' "$TEMP_ROOT/failure.err"

status=0
TEST_WORKER_EXIT=23 bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/worker.out" 2> "$TEMP_ROOT/worker.err" || status=$?
[[ $status == 23 ]]
await_log "$TEMP_ROOT/worker.err" 'mock worker diagnostic'

# The run wrapper also timestamps output when called without Slurm.
PYTHON_BIN="$TEMP_ROOT/venv/bin/python" VIRTUAL_ENV="$TEMP_ROOT/venv" \
    bash "$TEMP_ROOT/scripts/run_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/local.out" 2> "$TEMP_ROOT/local.err"
await_log "$TEMP_ROOT/local.out" 'mock game result'
grep -q '\[stdout\] mock game result' "$TEMP_ROOT/local.out"

# Submission must leave the wrapper flag out of sbatch's exported environment.
cat > "$TEMP_ROOT/submit-python" <<'EOF'
#!/usr/bin/env bash
if [[ $2 == *pathlib* ]]; then printf '%s\n' "$TEST_ROOT/results"; else printf '4\n'; fi
EOF
cat > "$TEMP_ROOT/sbatch" <<'EOF'
#!/usr/bin/env bash
[[ ${TOURNAMENT_LOGGING_ACTIVE:-0} == 0 ]] || exit 93
printf 'Submitted batch job 123\n'
EOF
chmod +x "$TEMP_ROOT/submit-python" "$TEMP_ROOT/sbatch"
TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/submit.out" 2> "$TEMP_ROOT/submit.err"
await_log "$TEMP_ROOT/submit.out" 'Submitted batch job 123'
await_log "$TEMP_ROOT/submit.err" 'EXIT status=0'
grep -q '\[submit_guide_tournament.sh\] START .*submit-python -c' "$TEMP_ROOT/submit.err"

# Keep the final line of a tool that exits without writing a newline.
bash -c 'source "$1"; tournament_init_logging test; printf partial' \
    _ "$ROOT/scripts/tournament_logging.sh" > "$TEMP_ROOT/partial.out" 2> "$TEMP_ROOT/partial.err"
await_log "$TEMP_ROOT/partial.out" '\[stdout\] partial'
printf 'Tournament logging checks passed\n'
