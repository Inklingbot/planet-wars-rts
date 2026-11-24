# Excluded guide agents

Audit date: 24 November 2026. All 75 originally selectable entries completed the execution check. **13 entries emitted rejected live-game orders**, and **two additional non-passive entries never launched a fleet**, during 60 ticks per side. All 15 are excluded from the selected catalogs. Execution passing alone does not establish functioning play. The [audit evidence](guide-agent-exclusions.json) records the results, rejected orders, and engine reasons. Original bot behavior is preserved for later repair in the stash.

| Runtime | Entries | Observed problem |
|---|---|---|
| JVM | `bocsimacko`, `dynamic-rhea`, `partial-rhea`, `partial-titans2`, `smarter`, `smarter2`, `smarter3`, `strategic-agent`, `titans2` | Orders from planets whose transporter is already active. Some source filters omit availability; `partial-titans2` loses transporter availability during observation conversion. |
| JVM | `pure-random`, `partial-pure-random` | Sources can be unowned or have an active transporter. |
| Python | `pure-random` | Sources can be unowned or have an active transporter. |
| Python | `FocusPolicy` | 52 non-positive ship orders: subtracting friendly incoming fleets makes estimated defense negative, and the allocation formula emits negative ship counts. |
| JVM | `partial-titans1` | No launch in 124 calls. Its evaluation reads the unchanged observation instead of the simulated state, giving every candidate the same score and retaining no-op. |
| JVM | `minimax` | No launch in 124 calls. Its two-ply search and strict first-best tie handling favor no-op before fleets arrive on these maps. Useful play remains unverified; this is not proof that it can never act in another state. |

The random baselines already existed in the repository. Their existing implementation files remain in place, and they are omitted from the new verified catalog. Eleven other excluded JVM imports and the Python `FocusPolicy` working implementation are stashed. These exclusions plus unrelated evaluator configuration changes are preserved rather than committed.

## Source-only bots that cannot currently be deployed

These never entered the runnable catalog and have no successful inference check. Their source snapshots are stashed:

| Bot/family | Missing work |
|---|---|
| Priwinn/Jono `PlanetWarsAgentMLP` | Compatible trained checkpoint/configuration and tested feature/action integration. |
| `PlanetWarsAgentGNN` | Trained weights/configuration, graph preprocessing, and tested graph/Gym dependencies. |
| `PlanetWarsAgentEdgeMLP`, `PlanetWarsAgentEdgeGNN` | Architecture-specific checkpoints and directed-pair encoders/decoders; graph dependencies for EdgeGNN. |
| `ppo_server.py` concrete `PlanetWarsAgent` | Checkpoint for its flattened-input architecture and server-environment adaptation. |
| `TorchAgent`, `TorchAgentGNN` (including Jono's wrapper) | Matching model classes, trained weights, saved arguments, preprocessing, and fork-helper integration. |
| Joseph `EventDrivenAllPlanetsGNNAgent` | Matching MaskablePPO archive and `SpatialGNNExtractor`, Gymnasium/Stable Baselines3/sb3_contrib integration, and validation of its 30-planet feature layout. |

Empty/commented prototypes (`SmarterAgent02`, `ForwardThinker/SmarterAgent3.kt`, `random/SmarterAgent5.kt`, inactive `RHEAAgent3`/`RHEAAgent` copies) need decision implementations. The unused DL4J `QNetwork` needs dependencies/integration and is not a separate deployed bot. These are also excluded. Fresh-weight linear `rl-agent` is functional and retained; its training quality is not established by this audit.

The retained 60 entries passed this bounded check with zero rejections and, except for the intentional `passive`/`do-nothing` baselines, at least one accepted launch. Other states or longer matches may expose additional problems; phase probes validate execution only. Re-run the strict smoke command in [guide-agents.md](guide-agents.md) before admitting additional entries.
