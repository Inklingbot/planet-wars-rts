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
mkdir -p "$TEMP_ROOT/scripts" "$TEMP_ROOT/.venv/bin"
cp "$ROOT/scripts/"{run_guide_tournament,submit_guide_tournament,tournament_logging}.sh "$TEMP_ROOT/scripts/"
cp "$ROOT/scripts/merge_guide_tournament.slurm.sh" "$TEMP_ROOT/scripts/"
cat > "$TEMP_ROOT/java" <<'EOF'
#!/usr/bin/env bash
printf 'openjdk version "%s"\n' "${TEST_JAVA_VERSION:-21.0.1}" >&2
EOF
cat > "$TEMP_ROOT/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
if [[ $1 == -m && $2 == pip && $3 == --disable-pip-version-check && $4 == install && $5 == --no-input && $6 == -r ]]; then
    [[ $7 == "$TEST_ROOT/app/src/main/python/requirements.txt" ]] || exit 94
    printf 'install\n' >> "$TEST_ROOT/pip-calls.txt"
    printf 'mock requirements installation\n'
    exit "${TEST_PIP_EXIT:-0}"
fi
if [[ $1 == -u && $2 == -c ]]; then
    printf 'mock prepared environment check\n' >&2
    [[ ${TEST_CHECK_EXIT:-0} == 0 ]] || exit "$TEST_CHECK_EXIT"
    printf '%s\n' "$0"
    exit 0
fi
if [[ $1 == -u && $2 == "$TEST_ROOT/tools/guide_tournament.py" && $3 == aggregate ]]; then
    [[ $4 == "$TEST_ROOT/results" && -e "$4/.aggregate.lock" ]] || exit 98
    printf 'Completed: 2; remaining: 0\n'
    exit "${TEST_MERGE_EXIT:-0}"
fi
[[ $1 == -u && $2 == "$TEST_ROOT/tools/guide_tournament.py" && $3 == run ]] || exit 91
[[ $VIRTUAL_ENV == "$(dirname -- "$(dirname -- "$0")")" && $PYTHONUNBUFFERED == 1 ]] || exit 92
printf '%s\n' "$@" > "$TEST_ROOT/worker-args.txt"
printf 'mock game result\n'
printf 'mock worker diagnostic\n' >&2
exit "${TEST_WORKER_EXIT:-0}"
EOF
chmod +x "$TEMP_ROOT/java" "$TEMP_ROOT/.venv/bin/python"
export TEST_ROOT="$TEMP_ROOT" SLURM_JOB_ID=123 SLURM_ARRAY_TASK_ID=2
export JAVA_BIN="$TEMP_ROOT/java"
unset TOURNAMENT_LOGGING_ACTIVE PYTHON_BIN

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
grep -q '\[guide_tournament.slurm.sh\] START .*\.venv/bin/python -u -c' "$TEMP_ROOT/success.err"
grep -q '\[guide_tournament.slurm.sh\] END status=0 elapsed=[0-9]*s' "$TEMP_ROOT/success.err"
grep -q '\[run_guide_tournament.sh\] ENTER' "$TEMP_ROOT/success.err"
grep -q '\[run_guide_tournament.sh\] EXEC .*python -u .*guide_tournament.py run' "$TEMP_ROOT/success.err"
! grep -q 'START\|mock prepared environment check' "$TEMP_ROOT/success.out"
[[ ! -e "$TEMP_ROOT/build/tournament-envs" ]]
printf '%s\n' -u "$TEMP_ROOT/tools/guide_tournament.py" run results/example --shard-index 2 --shard-count 4 --java "$TEMP_ROOT/java" > "$TEMP_ROOT/expected-args.txt"
diff -u "$TEMP_ROOT/expected-args.txt" "$TEMP_ROOT/worker-args.txt"

# A successful `java -version` is not enough: reject Java 17 before Python runs.
rm "$TEMP_ROOT/worker-args.txt"
status=0
TEST_JAVA_VERSION=17.0.1 bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/java17.out" 2> "$TEMP_ROOT/java17.err" || status=$?
[[ $status == 1 && ! -e "$TEMP_ROOT/worker-args.txt" ]]
await_log "$TEMP_ROOT/java17.err" 'Java 21 or newer is required'

status=0
TEST_CHECK_EXIT=17 bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/failure.out" 2> "$TEMP_ROOT/failure.err" || status=$?
[[ $status == 17 ]]
await_log "$TEMP_ROOT/failure.err" 'EXIT status=17'
grep -q 'END status=17' "$TEMP_ROOT/failure.err"
! grep -q 'run_guide_tournament.sh' "$TEMP_ROOT/failure.err"
grep -q 'Install .*requirements.txt.*login/build node' "$TEMP_ROOT/failure.err"

mkdir -p "$TEMP_ROOT/custom/bin"
cp "$TEMP_ROOT/.venv/bin/python" "$TEMP_ROOT/custom/bin/python"
PYTHON_BIN="$TEMP_ROOT/custom/bin/python" bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/custom.out" 2> "$TEMP_ROOT/custom.err"
await_log "$TEMP_ROOT/custom.out" 'mock game result'
grep -q 'SETUP ready python=.*custom/bin/python virtual_env=.*custom' "$TEMP_ROOT/custom.err"

status=0
PYTHON_BIN="$TEMP_ROOT/missing/python" bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/missing.out" 2> "$TEMP_ROOT/missing.err" || status=$?
[[ $status == 1 ]]
await_log "$TEMP_ROOT/missing.err" 'Python not found'

status=0
TEST_WORKER_EXIT=23 bash "$ROOT/scripts/guide_tournament.slurm.sh" results/example 4 "$TEMP_ROOT" \
    > "$TEMP_ROOT/worker.out" 2> "$TEMP_ROOT/worker.err" || status=$?
[[ $status == 23 ]]
await_log "$TEMP_ROOT/worker.err" 'mock worker diagnostic'

# The run wrapper also timestamps output when called without Slurm.
PYTHON_BIN="$TEMP_ROOT/.venv/bin/python" VIRTUAL_ENV="$TEMP_ROOT/.venv" \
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
[[ $PYTHON_BIN == "$TEST_ROOT/.venv/bin/python" && -s "$TEST_ROOT/pip-calls.txt" ]] || exit 95
printf 'submit\n' >> "$TEST_ROOT/sbatch-calls.txt"
printf '%s\n' "$*" >> "$TEST_ROOT/sbatch-args.txt"
if [[ $* == *--dependency=* ]]; then
    [[ $* == *--dependency=afterany:123* && $* != *--array=* ]] || exit 99
    [[ $* == *merge_guide_tournament.slurm.sh* && $* == *merge-%j.out* ]] || exit 100
    printf '124\n'
else
    [[ $* == *--array=* && $* == *--parsable* ]] || exit 101
    printf '123;test-cluster\n'
fi
EOF
chmod +x "$TEMP_ROOT/submit-python" "$TEMP_ROOT/sbatch"
TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/submit.out" 2> "$TEMP_ROOT/submit.err"
await_log "$TEMP_ROOT/submit.out" 'Submitted batch job 123'
[[ $(cat "$TEMP_ROOT/submit.out") == $'Submitted batch job 123 (tournament array)\nSubmitted batch job 124 (merge after array 123)' ]]
[[ ! -s "$TEMP_ROOT/submit.err" ]]
SUBMIT_LOGS=("$TEMP_ROOT/build/submission-logs/"*.log)
[[ ${#SUBMIT_LOGS[@]} == 1 ]]
grep -q 'START .*pip .*install' "${SUBMIT_LOGS[0]}"
grep -q 'dependency=afterany:123' "${SUBMIT_LOGS[0]}"

# A dry run installs nothing and submits nothing.
DRY_RUN=1 TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/dry.out" 2> "$TEMP_ROOT/dry.err"
await_log "$TEMP_ROOT/dry.out" 'sbatch '
[[ ! -s "$TEMP_ROOT/dry.err" ]]
[[ $(wc -l < "$TEMP_ROOT/pip-calls.txt") -eq 1 ]]
[[ $(wc -l < "$TEMP_ROOT/sbatch-calls.txt") -eq 2 ]]
grep -q 'dependency=afterany:ARRAY_JOB_ID' "$TEMP_ROOT/dry.out"

# A failed installation must stop submission and preserve pip's exit status.
status=0
TEST_PIP_EXIT=24 TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/pip-failure.out" 2> "$TEMP_ROOT/pip-failure.err" || status=$?
[[ $status == 24 ]]
grep -q 'Tournament submission failed (exit 24)' "$TEMP_ROOT/pip-failure.err"
grep -q 'mock requirements installation' "$TEMP_ROOT/pip-failure.err"
grep -q 'Submission log: .*build/submission-logs/submit\.' "$TEMP_ROOT/pip-failure.err"
[[ ! -s "$TEMP_ROOT/pip-failure.out" ]]
[[ $(wc -l < "$TEMP_ROOT/sbatch-calls.txt") -eq 2 ]]

# Without an override, Gradle must provision Java and export its path to sbatch.
cat > "$TEMP_ROOT/gradlew" <<'EOF'
#!/usr/bin/env bash
[[ $* == *:app:writeTournamentJavaLauncher* ]] || exit 96
printf 'resolve\n' >> "$TEST_ROOT/gradle-calls.txt"
[[ ${TEST_GRADLE_EXIT:-0} == 0 ]] || exit "$TEST_GRADLE_EXIT"
mkdir -p "$TEST_ROOT/build"
printf '%s\n' "$TEST_ROOT/java" > "$TEST_ROOT/build/tournament-java.txt"
EOF
unset JAVA_BIN
# Preview must not invoke Gradle.
DRY_RUN=1 TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/java-dry.out" 2> "$TEMP_ROOT/java-dry.err"
await_log "$TEMP_ROOT/java-dry.out" 'sbatch '
[[ ! -e "$TEMP_ROOT/gradle-calls.txt" ]]

cat > "$TEMP_ROOT/sbatch" <<'EOF'
#!/usr/bin/env bash
[[ ${TOURNAMENT_LOGGING_ACTIVE:-0} == 0 ]] || exit 93
[[ $JAVA_BIN == "$TEST_ROOT/java" ]] || exit 97
printf 'submit\n' >> "$TEST_ROOT/sbatch-calls.txt"
printf '%s\n' "$*" >> "$TEST_ROOT/sbatch-args.txt"
if [[ $* == *--dependency=* ]]; then
    [[ $* == *--dependency=afterany:123* && $* != *--array=* ]] || exit 99
    printf '124\n'
else
    printf '123\n'
fi
EOF
TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example --account=test --partition=cpu --time=02:00:00 \
    > "$TEMP_ROOT/java-submit.out" 2> "$TEMP_ROOT/java-submit.err"
await_log "$TEMP_ROOT/java-submit.out" 'Submitted batch job 123'
[[ $(cat "$TEMP_ROOT/java-submit.out") == $'Submitted batch job 123 (tournament array)\nSubmitted batch job 124 (merge after array 123)' ]]
[[ ! -s "$TEMP_ROOT/java-submit.err" ]]
[[ $(wc -l < "$TEMP_ROOT/gradle-calls.txt") -eq 1 ]]
[[ $(wc -l < "$TEMP_ROOT/sbatch-calls.txt") -eq 4 ]]
grep -- '--dependency=' "$TEMP_ROOT/sbatch-args.txt" | grep -q -- '--account=test --partition=cpu --time=02:00:00'

# A toolchain resolution failure must not submit an allocation.
status=0
TEST_GRADLE_EXIT=25 TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/java-failure.out" 2> "$TEMP_ROOT/java-failure.err" || status=$?
[[ $status == 25 ]]
grep -q 'Tournament submission failed (exit 25)' "$TEMP_ROOT/java-failure.err"
[[ ! -s "$TEMP_ROOT/java-failure.out" ]]
[[ $(wc -l < "$TEMP_ROOT/sbatch-calls.txt") -eq 4 ]]

# Slurm rejection reports diagnostics and preserves the nonzero exit status.
cat > "$TEMP_ROOT/sbatch" <<'EOF'
#!/usr/bin/env bash
printf 'sbatch: error: Invalid account\n' >&2
exit 26
EOF
status=0
JAVA_BIN="$TEMP_ROOT/java" TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/sbatch-failure.out" 2> "$TEMP_ROOT/sbatch-failure.err" || status=$?
[[ $status == 26 && ! -s "$TEMP_ROOT/sbatch-failure.out" ]]
grep -q 'Tournament submission failed (exit 26)' "$TEMP_ROOT/sbatch-failure.err"
grep -q 'sbatch: error: Invalid account' "$TEMP_ROOT/sbatch-failure.err"

# If only the dependent submission fails, the array remains queued and its ID
# is printed with an explicit warning so the user does not submit it twice.
cat > "$TEMP_ROOT/sbatch" <<'EOF'
#!/usr/bin/env bash
if [[ $* == *--dependency=* ]]; then
    printf 'sbatch: error: merge rejected\n' >&2
    exit 27
fi
printf '123\n'
EOF
status=0
JAVA_BIN="$TEMP_ROOT/java" TOURNAMENT_SUBMIT_PYTHON="$TEMP_ROOT/submit-python" PATH="$TEMP_ROOT:$PATH" \
    bash "$TEMP_ROOT/scripts/submit_guide_tournament.sh" results/example \
    > "$TEMP_ROOT/merge-submit-failure.out" 2> "$TEMP_ROOT/merge-submit-failure.err" || status=$?
[[ $status == 27 ]]
[[ $(cat "$TEMP_ROOT/merge-submit-failure.out") == 'Submitted batch job 123 (tournament array)' ]]
grep -q 'Tournament array 123 is already queued' "$TEMP_ROOT/merge-submit-failure.err"
grep -q 'merge rejected' "$TEMP_ROOT/merge-submit-failure.err"

# The merge worker runs only aggregation, under a lock, and propagates failure.
cat > "$TEMP_ROOT/flock" <<'EOF'
#!/usr/bin/env bash
[[ $* == '-x 9' ]] || exit 102
printf 'locked\n' >> "$TEST_ROOT/flock-calls.txt"
EOF
chmod +x "$TEMP_ROOT/flock"
PATH="$TEMP_ROOT:$PATH" PYTHON_BIN="$TEMP_ROOT/.venv/bin/python" \
    bash "$ROOT/scripts/merge_guide_tournament.slurm.sh" "$TEMP_ROOT/results" "$TEMP_ROOT" \
    > "$TEMP_ROOT/merge.out" 2> "$TEMP_ROOT/merge.err"
await_log "$TEMP_ROOT/merge.out" 'Completed: 2; remaining: 0'
grep -q 'locked' "$TEMP_ROOT/flock-calls.txt"
status=0
TEST_MERGE_EXIT=28 PATH="$TEMP_ROOT:$PATH" PYTHON_BIN="$TEMP_ROOT/.venv/bin/python" \
    bash "$ROOT/scripts/merge_guide_tournament.slurm.sh" "$TEMP_ROOT/results" "$TEMP_ROOT" \
    > "$TEMP_ROOT/merge-failure.out" 2> "$TEMP_ROOT/merge-failure.err" || status=$?
[[ $status == 28 ]]

# Keep the final line of a tool that exits without writing a newline.
bash -c 'source "$1"; tournament_init_logging test; printf partial' \
    _ "$ROOT/scripts/tournament_logging.sh" > "$TEMP_ROOT/partial.out" 2> "$TEMP_ROOT/partial.err"
await_log "$TEMP_ROOT/partial.out" '\[stdout\] partial'
printf 'Tournament logging checks passed\n'
