# Local MCTS versus Titan V3 on Slurm

Use `python:local-mcts` for this repository's `agents.mcts_agent.MCTSAgent`,
and `jvm:titans3` for `TeamTitansAgentV3`. Imported MCTS bots and the separate
Python Titan implementation have different IDs. The optional local MCTS entry
is not added to the default full-catalog tournament roster.

The example below runs 100 games on 50 maps, swapping sides on each map. It uses
the human game's 10 planets, 2,000-tick setting, and default MCTS evaluator, with
128 iterations, a 20-tick tree, 20 rollout ticks, and a 0.2-second soft deadline.
These are example settings; choose the intended budget before planning.
Titan V3 retains its implementation's default 90 ms internal limit. The common
2-second hard action timeout is an error cutoff, not either agent's search budget.

Run the commands yourself from the checkout on the cluster login/build node.
First ensure it contains the updated launcher files and the same MCTS source
you intend to evaluate. Existing frozen tournament directories must not be reused
with changed sources or JARs.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r app/src/main/python/requirements.txt
bash gradlew :app:shadowJar

.venv/bin/python tools/guide_tournament.py plan results/mcts-vs-titans3-100 \
    --agents python:local-mcts,jvm:titans3 \
    --games-per-pair 100 --seed 42 --planets 10 --max-ticks 2000 \
    --shard-unit map --action-ms 2000 --game-seconds 1200 \
    --mcts-iterations 128 --mcts-tree-depth 20 --mcts-rollout-depth 20 \
    --mcts-time-limit 0.2 --mcts-seed 42
```

The manifest freezes the MCTS configuration, map seeds, rules, Python/tool sources,
and JAR identity. `--shard-unit map` spreads one matchup across multiple array
tasks while keeping each map's two player assignments together. Old manifests
retain the original per-pair sharding behavior.

Preview the submission, then submit. Append your site's account/partition options
to these commands if required.

```bash
DRY_RUN=1 ARRAY_TASKS=50 MAX_CONCURRENT=10 \
    bash scripts/submit_guide_tournament.sh results/mcts-vs-titans3-100 \
    --time=01:00:00 --mem-per-cpu=4096M --mail-type=NONE

ARRAY_TASKS=50 MAX_CONCURRENT=10 \
    bash scripts/submit_guide_tournament.sh results/mcts-vs-titans3-100 \
    --time=01:00:00 --mem-per-cpu=4096M --mail-type=NONE
```

Each of the 50 tasks owns one map (two games); at most 10 tasks run together.
The submission helper prepares the selected Java toolchain and queues a merge
after the game array ends. No separate MCTS server is needed: each game starts
an isolated Python server with its frozen configuration and an automatically
assigned local port.

Monitor with `squeue -u "$USER"` and inspect the tournament directory's `slurm/`
logs. Standings, results, missing-game counts, and tournament-format replays are
written under `results/mcts-vs-titans3-100/`. Repeating the submission command
resumes unfinished games without rerunning completed games. Different array sizes
are safe on resume. See [the tournament guide](guide-tournament.md) for result
rules, module configuration, and diagnostics.
