# Verified guide agents

The selected catalog contains **46 JVM and 14 Python entries**. These include existing baselines, aliases, and fork variants; they are not 60 independent algorithms. Each entry passed the 60-tick-per-side compatibility check with zero rejected live-game orders. Every entry except the intentional passive baselines also launched a fleet. The full investigation and excluded entries are documented in [guide-agent-exclusions.md](guide-agent-exclusions.md).

## Run

Use Java 21 and the normal Python dependencies, including NumPy:

```powershell
./gradlew.bat :app:runGuideAgents '-PguideArgs=--list'
./gradlew.bat :app:runGuideAgents '-PguideArgs=--agent choco --ticks 60'
$env:PYTHONPATH = 'app/src/main/python'
python -m runner_utils.run_guide_agent --list
python -m runner_utils.run_guide_agent genetic --port 8765
```

JVM callers use `GuideAgentCatalog.create(id)`, returning `UnifiedPlanetWarsAgent`; Python callers use `agents.guide_catalog.create_agent(id)`. Each call creates a new instance. The Python launcher uses the existing websocket/RPC server, binds to `127.0.0.1` by default, and creates a fresh agent per initialization.

The JVM catalog adapts full, partial, and remote-partial observation interfaces. Full-state controllers use the existing hidden-state reconstruction adapter in partial games. Timing baselines use a 1 ms delay. `rl-agent` starts with fresh linear Q-learning weights and writes artifacts under ignored `build/guide-rl`; it is not a pretrained policy.

## Verify

```powershell
./gradlew.bat :app:writeGuideClasspath :app:test --offline
python tools/smoke_guide_agents.py --runtime all --ticks 60 --require-legal-actions --require-active-play --report build/guide-smoke-selected.json
$env:PYTHONPATH = 'app/src/main/python'
python -m unittest discover -s app/src/test/python -v
```

Pass `--java path/to/java21.exe` if Java 21 is not on PATH. Each bot runs in an isolated process with a 90-second timeout. The smoke test exercises both player assignments, lifecycle reset, a scripted incoming fleet, live-state immutability, finite values, middle/late phase calls, and the game-over hook. JVM checks use complete and hidden observations. Only live-game orders are checked for legality; separate phase probes check execution and finite output. The [result snapshot](guide-agent-smoke.json) covers the selected catalog. This is a bounded compatibility check, not an exhaustive guarantee, full-game benchmark, or measure of playing strength. Search budgets and random choices can change results between runs.

## Sources and regeneration

Original upstream files and MIT licenses are under `third_party/guide_agents`. `sources.json` records repository, commit, original path, download URL, and SHA-256; `catalog.json` maps them to namespaced working copies under `app/src/main/{kotlin,java}/games/planetwars/agents/imported` and `app/src/main/python/agents/imported`. Only selected imports and their supporting sources/licenses are included. The shared original policy module preserves upstream provenance; the excluded `FocusPolicy` is removed from its generated working copy.

`tools/guide-agent-selection.json` records the audited IDs. `python tools/integrate_guide_agents.py` regenerates selected working copies and the JVM class registry from the pinned sources without network access. Python factories are maintained in `agents/guide_catalog.py`. Regression tests verify source hashes and selected snapshot coverage. The bulk downloader, unselected source snapshots, original guide, and unfinished imports are preserved in the stash.

Compatibility adaptations isolate packages, repair helper imports, pass the Kotlin callback argument from Java, relocate Kanika's imports, and adapt Gym policy state. The defensive policy uses fleet owner/destination/size and returns no-op without an available donor. Its regression tests cover a captured departure planet and no donor.

`optimized-rhea` uses its own `RheaRollout` helper: candidate simulations start from independent copies, use the actual match parameters, and decode each move from the evolving simulated state. Simulation and execution share the same truncating/clamped index conversion and ship-allocation rule, including no-op below one source ship. The agent saves the optimized winner for the next turn and resets its sequence and mutation rate for each new game. These adaptations are reproduced by the integration script; the shared evolutionary helper and other bots retain their existing behavior. `python-titan` keeps fractional launch sizes instead of rounding fractions down to zero. Historical smoke/pilot snapshots describe their recorded versions; changed sources/JARs require a new tournament manifest.
