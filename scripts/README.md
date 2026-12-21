# Tournament scripts

Run these commands from the repository root in Bash on Linux/WSL.
See the [tournament guide](../docs/guide-tournament.md) for schedule settings,
game rules, results, and resume behavior.

## Prepare once

Use Python 3.10+ and a Java version supported by Gradle 8.12 (Java 17 or 21).
Gradle automatically finds or downloads and extracts the Java 21 toolchain.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r app/src/main/python/requirements.txt
bash gradlew :app:shadowJar
python tools/guide_tournament.py plan results/guide-tournament
```

After planning, keep the JAR and tournament Python sources unchanged to preserve
the frozen schedule. The submission helper resolves Java without rebuilding it.

## Submit to Slurm

Submission stays quiet during setup and prints the array and merge job IDs
on success. If setup or submission fails, it prints the captured diagnostics to
stderr and exits with a nonzero status. Worker `.out` and `.err` logging is
unchanged. Dry-run mode prints both commands, using `ARRAY_JOB_ID` as the
dependency placeholder for the merge.

One merge job is automatically queued with `afterany:ARRAY_JOB_ID`. It runs on
a compute node after every array task finishes, even if tasks failed or were
cancelled, and writes standings from completed games. Missing games remain
listed in `summary.json`. Merge jobs for the same directory take a shared
filesystem lock to prevent overlapping report writes. Scheduler resource,
account, and partition options passed to the helper apply to both jobs.

```text
Submitted batch job 123 (tournament array)
Submitted batch job 124 (merge after array 123)
```

The merge writes logs to `slurm/merge-JOB_ID.out` and `slurm/merge-JOB_ID.err`
under the tournament directory. It performs no package installation or JAR
build. If the merge submission fails after the array was accepted, the helper
prints the array ID and an error; the array remains queued.

Setup logs are retained in `build/submission-logs/submit.*.log`, including while
submission is still running. To inspect a silent submission, open another
terminal in the same checkout and run:

```bash
ls -t build/submission-logs/submit.*.log
# Use the newest filename from the list
tail -f build/submission-logs/submit.ACTUAL_NAME.log
```

The last `START` without a matching `END` identifies the command still running.
Python package installation is noninteractive, and Gradle receives no terminal
input. Network downloads, Gradle locks, and the scheduler can still take time;
their diagnostics are written to the log. Logs stay local under ignored `build/`.

```bash
bash scripts/submit_guide_tournament.sh results/guide-tournament

# Override array size, concurrency, and scheduler resources
ARRAY_TASKS=256 MAX_CONCURRENT=20 \
    bash scripts/submit_guide_tournament.sh results/guide-tournament \
    --time=04:00:00 --mem-per-cpu=4096M

# Preview only; no package installation, Gradle invocation, or submission
DRY_RUN=1 bash scripts/submit_guide_tournament.sh results/guide-tournament
```

The helper installs requirements into the existing `.venv`, asks Gradle for
Java 21 (downloading/extracting it if needed), and exports that executable's path
to every worker. No manual JDK extraction, module selection, or `JAVA_BIN`
configuration is needed. Run submission on a login/build node with network
access. The checkout, `.venv`, results, and Gradle's selected JDK must be on
storage accessible to compute nodes. A pre-existing `JAVA_BIN` explicitly
overrides automatic Java selection; `unset JAVA_BIN` restores the default.

Append your site's `--account` and `--partition` options as needed. Review
the mail recipient in `guide_tournament.slurm.sh` before submitting.

## Local run

Select Gradle's Java 21 toolchain for the current shell:

```bash
bash gradlew :app:writeTournamentJavaLauncher
export JAVA_BIN="$(cat build/tournament-java.txt)"
export PYTHON_BIN="$PWD/.venv/bin/python"

# Attempt six unfinished games from selected pairings
bash scripts/run_guide_tournament.sh results/guide-tournament \
    --pairs 0,45,46 --limit 6

# Resume all remaining games
bash scripts/run_guide_tournament.sh results/guide-tournament
```

## Monitor and resume

```bash
squeue -u "$USER"
# Replace JOB_ID and TASK_ID with the actual numbers
tail -f results/guide-tournament/slurm/JOB_ID_TASK_ID.err
sacct -j JOB_ID --format=JobID,State,ExitCode,Elapsed

# Resubmit the same tournament to finish missing games
bash scripts/submit_guide_tournament.sh results/guide-tournament
# Standings are merged automatically after the array ends
```

To attach a merge to an array that is already queued, replace `ARRAY_JOB_ID`
below with its numeric ID. Include your site's account/partition options:

```bash
sbatch --dependency=afterany:ARRAY_JOB_ID --chdir="$PWD" \
    --output="$PWD/results/guide-tournament/slurm/merge-%j.out" \
    --error="$PWD/results/guide-tournament/slurm/merge-%j.err" \
    scripts/merge_guide_tournament.slurm.sh "$PWD/results/guide-tournament" "$PWD"
```

Use the lock-protected merge script for any manual report generation too:

```bash
bash scripts/merge_guide_tournament.slurm.sh "$PWD/results/guide-tournament" "$PWD"
```

Do not run the bare Python `aggregate` command concurrently with a merge job;
that command does not acquire the merge lock.

| Script | Purpose |
| --- | --- |
| `submit_guide_tournament.sh` | Prepare Python requirements and Java on the login node, then submit the Slurm array and dependent merge. |
| `guide_tournament.slurm.sh` | Check Java 21+ and prepared Python dependencies on a compute node, then run one shard. No downloads or builds. |
| `merge_guide_tournament.slurm.sh` | Merge completed results on a compute node after the array ends, holding a lock for the full aggregation. |
| `run_guide_tournament.sh` | Forward run options to the tournament supervisor with timestamped output and numerical-library thread limits. |
| `tournament_logging.sh` | Shared logging helper sourced by launchers. |
