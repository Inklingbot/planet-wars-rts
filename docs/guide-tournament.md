# Guide tournament: local pilot and Slurm

For this repository's Python MCTS against Team Titans V3, see the
[targeted MCTS matchup](mcts-vs-titans.md), including per-map cluster parallelism.

The full catalog has 60 runtime-qualified entries, including aliases and intentional passive baselines. The default schedule contains 1,770 unordered pairings and 17,700 games (590 per entry). Every pairing uses the same five seeded maps; each map is reset and played with both player assignments. Map generation is repeatable; upstream random and wall-clock search policies are not guaranteed deterministic.

## Prepare once

Once the tournament implementation is committed and pushed, clone its branch on the cluster:

```bash
git clone --branch feature/guide-tournament https://github.com/Inklingbot/planet-wars-rts.git
cd planet-wars-rts
```

Use Java 21 and Python 3.10+ with the repository requirements. No GPU is required. Build the JAR and create the manifest once in a build/login session or allocated session where the required software is available, not independently in each array task:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r app/src/main/python/requirements.txt
bash gradlew :app:shadowJar
python tools/guide_tournament.py plan results/guide-tournament
```

Windows: use `./gradlew.bat :app:shadowJar` and `python` in place of `python3`. The default JAR is `app/build/libs/client-server.jar`. `--jar` accepts another location. The plan command starts no games and refuses to overwrite an existing manifest.

Defaults are full observation, 20 planets, the engine's 2,000-tick setting, 2 seconds per action, 30 seconds per initialization/hook, 1 GiB JVM heap, and 1,200 seconds per game process. Initialization includes Python imports, separately from JVM game wall time. These limits are provisional: set `--action-ms`, `--startup-ms`, `--heap-mb`, and `--game-seconds` when planning after timing your pilot. Rules are frozen in the manifest, including map seeds, roster, JAR hash, Python/tool source hashes, and replay setting. Use a new directory for a different configuration. A full schedule with final limits can reuse pilot results only if they used that same manifest and artifacts.

## Local pilot

```powershell
python tools/guide_tournament.py run results/guide-tournament --pairs 0,45,46 --limit 6 --java path/to/java21.exe
python tools/guide_tournament.py aggregate results/guide-tournament
```

Pair indices and runtime-qualified participants are listed in `manifest.json`. Choose JVM/JVM, JVM/Python, Python/Python, and expensive search pairings there. `--limit` counts unfinished games attempted, not skipped results. Rerunning resumes automatically. For a tiny separate development schedule, pass `--agents jvm:greedy,python:greedy --games-per-pair 2` to `plan`. To pilot the eventual full tournament, keep all 60 entries in the manifest and select pairs only on `run`.

Use the local pilot to calibrate limits, then clone the same commit on HPC, build the JAR there, and create the full tournament manifest with those limits. Keep the clone and results on shared storage. After planning, do not rebuild the JAR or change executable sources: their hashes are frozen for safe resume. Runtime versions/platform are recorded in each result.

Cloning carries source code, not local pilot results or ignored build artifacts. If you want to count completed local pilot games toward the HPC tournament, transfer their tournament directory and the **exact JAR used locally** separately, and check out the same source commit. Rebuilding on another machine may change the JAR hash. Otherwise, start a fresh HPC manifest and use the pilot only for calibration. Absolute Windows paths are not stored in the manifest; Python/tool source hashes normalize CRLF/LF.

## Submit with Slurm

Prepare the Python environment and JAR once using the commands under **Prepare once**, on a login/build node with network access. Array jobs only check and use the prepared environment; they never install packages or invoke Gradle. No separate `tournament-env.sh` is needed or sourced. Put your site's Java/Python module-load commands in the marked section of `scripts/guide_tournament.slurm.sh`, or export `TOURNAMENT_MODULES` as a space-separated list of the real module names before submission. The job uses a login Bash shell to initialize the site's module command. No container is assumed.

Once modules are loaded, the job uses `PYTHON_BIN`, defaulting to the checkout's `.venv/bin/python`. It checks Python 3.10+ and imports the runtime dependencies before starting the tournament. A missing interpreter or dependency fails immediately with instructions to repair the environment on a login/build node. No environment is created under `build/tournament-envs/` by the job. If you previously prepared an environment there with `tools/setup_tournament_env.py`, you can reuse it by setting `PYTHON_BIN` to its `bin/python`.

The submission helper uses a standard-library Python on the login node, selectable via `TOURNAMENT_SUBMIT_PYTHON`, to read the manifest. Before calling `sbatch`, it sets `PYTHON_BIN` to the checkout's `.venv/bin/python` and runs that interpreter's `pip install -r app/src/main/python/requirements.txt`. Run the helper on a login/build node with package-index access. The `.venv` must already exist; installation failure stops submission. The built JAR and manifest must already exist and are not rebuilt. Compute nodes do not need access to PyPI or Gradle distribution servers. The clone, prepared environment, and results must be on storage shared by the participating nodes, and the environment must be compatible with their Python modules and operating system.

```bash
MAX_CONCURRENT=20 ARRAY_TASKS=256 bash scripts/submit_guide_tournament.sh \
    results/guide-tournament --time=04:00:00 --mem-per-cpu=4096M
```

The submission helper selects `.venv` and installs requirements automatically, so no manual `export PYTHON_BIN` or pip command is needed. It also runs `:app:writeTournamentJavaLauncher`: Gradle finds or downloads and extracts Java 21, writes its executable path to `build/tournament-java.txt`, and the helper exports `JAVA_BIN` to all array workers. This task does not compile sources or rebuild the JAR. No manual JDK extraction or Java module configuration is needed. An explicitly set `JAVA_BIN` overrides this step; unset it to use automatic selection. The selected JDK (normally under `~/.gradle/jdks`) must be accessible from compute nodes. Do not rebuild the JAR for an existing frozen manifest.

Append your site's `--account`/`--partition` options as needed. Defaults in the job script request one node, one task, one CPU, 4 GiB memory, and one hour. The example overrides wall time; calibrate it locally. `ARRAY_TASKS=1770` gives one pairing per task if your site permits that array size; 256 distributes pairings by index modulo 256. `MAX_CONCURRENT` caps running array elements. Each element runs its assigned games serially, with numerical-library threads constrained to one. The memory request covers the JVM heap plus Python servers/native overhead and must be measured during the pilot.

The helper also submits one `merge_guide_tournament.slurm.sh` job with `--dependency=afterany:ARRAY_JOB_ID`. Slurm releases it after every task in that array terminates, including failed or cancelled tasks, so partial standings and missing-game counts are still produced. It runs on a compute node using the prepared Python environment, with the same scheduler options supplied to the helper. Terminal output contains the array and merge job IDs. Merge logs are `slurm/merge-JOB_ID.out` and `.err`. No manual merge command is needed. Repeated submissions queue a new merge each time; merges take an exclusive `.aggregate.lock` for the whole aggregation to prevent temporary-file and report collisions. Manual bare Python `aggregate` calls do not take this lock and must not overlap a merge job. See the [scripts README](../scripts/README.md) to attach a merge to an already queued array or run the lock-protected merge manually.

Use `DRY_RUN=1` to print both submission commands without installing packages, invoking Gradle, or submitting. The merge command uses an `ARRAY_JOB_ID` placeholder. The helper creates log directories before calling `sbatch`. Array logs use `%A_%a` job/task identifiers. Array tasks leave the prepared Python environment and frozen JAR unchanged. A shared filesystem with working advisory locks and atomic rename is required. Each game has an OS lock; overlapping jobs cannot overwrite its result. A locked game causes that worker to exit, rather than treating another worker's in-flight game as finished.

Cancellation or Slurm wall-time expiry leaves completed games intact. Submit the same command again to finish missing games. Changing shard count/concurrency is safe because ownership is by game ID. The supervisor cleans up child processes on SIGTERM. Every attempt has a separate working directory, preventing retries from loading partial RL weights and preserving failure logs/replays after node failures. Do not use node-local scratch as the sole results location.

If a worker reports `Code or JAR differs from the frozen schedule`, inspect the differences without running games or changing files:

```bash
.venv/bin/python tools/check_tournament_artifacts.py results/guide-tournament
```

The report lists a changed/missing JAR and changed/added/missing Python sources. Supply `--jar` if the run uses a custom JAR. Shell launcher edits and installed packages are not included in this artifact comparison. Restore the original JAR/source files to resume an existing tournament. If you intend to use changed artifacts, create a new tournament directory with the intended planning options. Do not rewrite an existing manifest to make mismatches pass; completed results refer to its original hash.

### Reading the job logs

Both `slurm/<job>_<task>.out` and `.err` prefix each received line with a timestamp (including UTC offset), elapsed seconds since the launcher started, job/task IDs, and the stream name. Python runs unbuffered so its progress appears promptly. Launcher diagnostics go to `.err`; tournament progress goes to `.out`. Dependency-check diagnostics also go to `.err`, because the check's stdout is reserved for returning the selected Python path.

`ENTER` names the current shell script, its source path, working directory, and host. `START`/`END` show setup commands, their exit status, and duration. `EXEC` shows the exact command when a shell hands control to the next script or to Python; the shell is replaced so Slurm signals still reach the tournament supervisor. For example:

```text
[2026-12-11T15:00:00+0000] [+0s] [job=123 task=2] [stderr] [guide_tournament.slurm.sh] SETUP checking prepared Python environment: /repo/.venv/bin/python (no installation)
[2026-12-11T15:00:02+0000] [+2s] [job=123 task=2] [stderr] [guide_tournament.slurm.sh] SETUP ready python=/repo/.venv/bin/python virtual_env=/repo/.venv
[2026-12-11T15:00:02+0000] [+2s] [job=123 task=2] [stderr] [run_guide_tournament.sh] EXEC (replacing shell) /repo/.venv/bin/python -u /repo/tools/guide_tournament.py run ...
```

`submit_guide_tournament.sh` keeps login-node setup output quiet and prints the array and merge job IDs on success. If setup or submission fails, it prints the captured diagnostics to stderr and preserves the failing exit status. If only merge submission fails, the array remains queued; its ID and a warning are printed so you can attach a merge without submitting the array again. Dry-run mode prints both submission commands. No asynchronous terminal log readers are started by the submission helper. The allocated job's log starts in `guide_tournament.slurm.sh`, then enters `run_guide_tournament.sh` and runs `tools/guide_tournament.py`. Timestamps describe when output is read, not simulation ticks; per-game subprocess logs remain in their attempt directories. After the final `EXEC`, Slurm records the Python process's exit status (there is no shell `END` message). Inspect it with `sacct -j <job-id> --format=JobID,State,ExitCode,Elapsed`.

## Results and rules

```bash
python tools/guide_tournament.py aggregate results/guide-tournament
```

Outputs: `standings.md`, `standings.csv`, `summary.json` (including matchup matrix and missing game/pair IDs), and `games.jsonl`. Aggregate into these shared summary files from one process, after jobs finish or while inspecting a partial run. Partial rankings use accumulated points; compare played counts before interpreting them.

Each game directory has an atomically published `result.json` pointing to its successful `attempt-*` subdirectory, containing logs and optionally `replay.jsonl.gz`. Replays contain initial state/params, proposed actions per tick, and final state/result; they use a tournament-specific JSONL format and the same engine to reconstruct intermediate states. `plan --no-replay` disables them. Measure disk size in the pilot before enabling all 17,700 replays. Failed attempts are logged as `infra-*.json` and do not enter standings; their attempt directories remain available for diagnosis.

Scoring is 1 point per win, 0.5 per draw. Matches use the existing engine's elimination/tick-limit termination and `getLeader()` adjudication (ships on planets, excluding fleets). The current engine terminates when `gameTick > maxTicks`, so the 2,000 setting can execute 2,001 steps. Rejected orders use the engine's existing no-op behavior and are counted, not silently repaired or automatic forfeits. Non-finite actions, wrong player actions, caught bot exceptions, and per-call timeouts forfeit the game. Lifecycle-hook errors after completion are reported without changing the result. Infrastructure failures/hard process crashes and whole-game wall-time expiry remain unfinished, receive one automatic retry by default, then cause a nonzero worker exit. They are never assigned an arbitrary winner. Fresh instances and per-game working directories isolate RL weights and logs between games.
