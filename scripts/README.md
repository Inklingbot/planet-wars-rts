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

Submission stays quiet during setup and prints only `Submitted batch job JOB_ID`
on success. If setup or submission fails, it prints the captured diagnostics to
stderr and exits with a nonzero status. Worker `.out` and `.err` logging is
unchanged. Dry-run mode prints only the command it would submit.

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
.venv/bin/python tools/guide_tournament.py aggregate results/guide-tournament
```

| Script | Purpose |
| --- | --- |
| `submit_guide_tournament.sh` | Prepare Python requirements and Java on the login node, then submit the Slurm array. |
| `guide_tournament.slurm.sh` | Check Java 21+ and prepared Python dependencies on a compute node, then run one shard. No downloads or builds. |
| `run_guide_tournament.sh` | Forward run options to the tournament supervisor with timestamped output and numerical-library thread limits. |
| `tournament_logging.sh` | Shared logging helper sourced by launchers. |
