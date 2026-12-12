# Guide tournament: local pilot and Slurm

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

The Slurm job sets up its Python environment **after allocation on the compute node**. No separate `tournament-env.sh` is needed or sourced. Put your site's Java/Python module-load commands in the marked section of `scripts/guide_tournament.slurm.sh`, or export `TOURNAMENT_MODULES` as a space-separated list of the real module names before submission. The job uses a login Bash shell to initialize the site's module command. No container is assumed.

Once modules are loaded, the job uses `python3` (or `TOURNAMENT_BASE_PYTHON`) to create a virtual environment under ignored `build/tournament-envs/` and install `app/src/main/python/requirements.txt`. A shared OS lock serializes installation across array tasks; subsequent tasks check and reuse the ready environment. Different Python builds or requirements get separate environments. Interrupted installation is retried by the next task without marking the environment ready. Setup, pip output, and errors appear in the Slurm logs, followed by an explicit starting-tournament message.

The submission helper needs only a standard-library Python on the login node, selectable via `TOURNAMENT_SUBMIT_PYTHON`; it does not need access to the compute-node virtual environment. The built JAR and manifest must already exist. The compute node needs access to PyPI or your configured pip mirror/wheel cache for the first setup. Site `PIP_INDEX_URL`, `PIP_FIND_LINKS`, and `PIP_NO_INDEX` settings are inherited. The clone, environment cache, and results must be on storage shared by the participating nodes.

```bash
MAX_CONCURRENT=20 ARRAY_TASKS=256 bash scripts/submit_guide_tournament.sh \
    results/guide-tournament --time=04:00:00 --mem-per-cpu=4096M
```

Append your site's `--account`/`--partition` options as needed. Defaults in the job script request one node, one task, one CPU, 4 GiB memory, and one hour. The example overrides wall time; calibrate it locally. `ARRAY_TASKS=1770` gives one pairing per task if your site permits that array size; 256 distributes pairings by index modulo 256. `MAX_CONCURRENT` caps running array elements. Each element runs its assigned games serially, with numerical-library threads constrained to one. The memory request covers the JVM heap plus Python servers/native overhead and must be measured during the pilot.

Use `DRY_RUN=1` to print the submission command without submitting. The helper creates log directories before calling `sbatch`. Logs use `%A_%a` job/task identifiers. The job installs Python packages on the first compute-node setup and reuses them afterward; it never rebuilds the frozen JAR. A shared filesystem with working advisory locks and atomic rename is required. Each game has an OS lock; overlapping jobs cannot overwrite its result. A locked game causes that worker to exit, rather than treating another worker's in-flight game as finished.

Cancellation or Slurm wall-time expiry leaves completed games intact. Submit the same command again to finish missing games. Changing shard count/concurrency is safe because ownership is by game ID. The supervisor cleans up child processes on SIGTERM. Every attempt has a separate working directory, preventing retries from loading partial RL weights and preserving failure logs/replays after node failures. Do not use node-local scratch as the sole results location.

### Reading the job logs

Both `slurm/<job>_<task>.out` and `.err` prefix each received line with a timestamp (including UTC offset), elapsed seconds since the launcher started, job/task IDs, and the stream name. Python runs unbuffered so its progress appears promptly. Launcher diagnostics go to `.err`; tournament progress goes to `.out`. Setup/pip diagnostics also go to `.err`, because setup's stdout is reserved for returning the environment's Python path.

`ENTER` names the current shell script, its source path, working directory, and host. `START`/`END` show setup commands, their exit status, and duration. `EXEC` shows the exact command when a shell hands control to the next script or to Python; the shell is replaced so Slurm signals still reach the tournament supervisor. For example:

```text
[2026-12-11T15:00:00+0000] [+0s] [job=123 task=2] [stderr] [guide_tournament.slurm.sh] START python3 -u /repo/tools/setup_tournament_env.py --root /repo
[2026-12-11T15:00:08+0000] [+8s] [job=123 task=2] [stderr] [guide_tournament.slurm.sh] END status=0 elapsed=8s python3 -u /repo/tools/setup_tournament_env.py --root /repo
[2026-12-11T15:00:08+0000] [+8s] [job=123 task=2] [stderr] [run_guide_tournament.sh] EXEC (replacing shell) /repo/build/tournament-envs/.../bin/python -u /repo/tools/guide_tournament.py run ...
```

`submit_guide_tournament.sh` reports its login-node Python commands in the submitting terminal; the allocated job's log starts in `guide_tournament.slurm.sh`, then enters `run_guide_tournament.sh` and runs `tools/guide_tournament.py`. Timestamps describe when output is read, not simulation ticks; per-game subprocess logs remain in their attempt directories. After the final `EXEC`, Slurm records the Python process's exit status (there is no shell `END` message). Inspect it with `sacct -j <job-id> --format=JobID,State,ExitCode,Elapsed`.

## Results and rules

```bash
python tools/guide_tournament.py aggregate results/guide-tournament
```

Outputs: `standings.md`, `standings.csv`, `summary.json` (including matchup matrix and missing game/pair IDs), and `games.jsonl`. Aggregate into these shared summary files from one process, after jobs finish or while inspecting a partial run. Partial rankings use accumulated points; compare played counts before interpreting them.

Each game directory has an atomically published `result.json` pointing to its successful `attempt-*` subdirectory, containing logs and optionally `replay.jsonl.gz`. Replays contain initial state/params, proposed actions per tick, and final state/result; they use a tournament-specific JSONL format and the same engine to reconstruct intermediate states. `plan --no-replay` disables them. Measure disk size in the pilot before enabling all 17,700 replays. Failed attempts are logged as `infra-*.json` and do not enter standings; their attempt directories remain available for diagnosis.

Scoring is 1 point per win, 0.5 per draw. Matches use the existing engine's elimination/tick-limit termination and `getLeader()` adjudication (ships on planets, excluding fleets). The current engine terminates when `gameTick > maxTicks`, so the 2,000 setting can execute 2,001 steps. Rejected orders use the engine's existing no-op behavior and are counted, not silently repaired or automatic forfeits. Non-finite actions, wrong player actions, caught bot exceptions, and per-call timeouts forfeit the game. Lifecycle-hook errors after completion are reported without changing the result. Infrastructure failures/hard process crashes and whole-game wall-time expiry remain unfinished, receive one automatic retry by default, then cause a nonzero worker exit. They are never assigned an arbitrary winner. Fresh instances and per-game working directories isolate RL weights and logs between games.
