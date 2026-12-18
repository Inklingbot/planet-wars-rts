"""Paired MCTS budget comparison, with per-decision node counts and replays.

    python -u -m examples.mcts_duel --games 10 --workers 4

Uses GameParams defaults and full iteration budgets without a time cutoff.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
from dataclasses import asdict
import json
from pathlib import Path
import random
import time

from agents.mcts_agent import MCTSAgent
from core.forward_model import ForwardModel
from core.game_replay import GameReplayLogger, agent_analysis
from core.game_state import GameParams, Player
from core.game_state_factory import GameStateFactory
from examples.mcts_battle import _new_replay_dir
from search.mcts import MCTSConfig


BUDGETS = {"wide": (100, 5, 10), "deep": (10, 20, 30)}
METRICS = ("iterations", "tree_size", "nodes_expanded", "deepest_tree_tick",
           "deepest_simulated_tick", "elapsed_seconds")


def play_game(index, seed, directory, max_ticks):
    map_seed = seed + index // 2
    random.seed(map_seed)
    params = GameParams(max_ticks=max_ticks)
    wide_side = Player.Player1 if index % 2 == 0 else Player.Player2
    sides = {"wide": wide_side, "deep": wide_side.opponent()}
    agents = {}
    for name, (iterations, depth, rollout) in BUDGETS.items():
        agents[name] = MCTSAgent(MCTSConfig(iterations=iterations, tree_depth=depth,
                                          rollout_depth=rollout, seed=seed))
        agents[name].prepare_to_play_as(sides[name], params)
    model = ForwardModel(GameStateFactory(params).create_game(), params)
    replay = GameReplayLogger(directory / f"game-{index + 1:02d}.json")
    replay.start(model.state, params, {
        sides[name]: f"MCTS {name} {BUDGETS[name]}" for name in agents})
    totals = {name: dict.fromkeys(METRICS, 0) for name in agents}
    ranges = {name: {key: [float("inf"), 0] for key in METRICS} for name in agents}
    decisions = 0
    started = time.perf_counter()
    csv_path = directory / f"decisions-{index + 1:02d}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("game", "map_seed", "tick", "agent", "side", *METRICS))
        writer.writeheader()
        while not model.is_terminal():
            before = model.state.model_copy(deep=True)
            actions = {}
            analyses = {}
            for name, agent in agents.items():
                actions[sides[name]] = agent.get_action(model.state)
                result = agent.last_result
                assert result.iterations == BUDGETS[name][0]
                assert result.tree_size == result.nodes_expanded + 1
                values = {key: getattr(result, key) for key in METRICS}
                writer.writerow({"game": index + 1, "map_seed": map_seed,
                                 "tick": before.game_tick, "agent": name,
                                 "side": sides[name].value, **values})
                for key, value in values.items():
                    totals[name][key] += value
                    ranges[name][key][0] = min(ranges[name][key][0], value)
                    ranges[name][key][1] = max(ranges[name][key][1], value)
                analyses[sides[name]] = agent_analysis(agent)
            model.step(actions)
            replay.record_tick(before, actions, model.state, analyses)
            decisions += 1
            if decisions % 50 == 0:
                stream.flush()
                print(f"Game {index + 1}: tick {decisions}; elapsed {time.perf_counter() - started:.1f}s",
                      flush=True)
    winner = model.get_leader()
    replay.finish(model.state, winner)
    outcome = next((name for name in agents if sides[name] == winner), "draw")
    result = {"game": index + 1, "map_seed": map_seed,
              "sides": {name: side.value for name, side in sides.items()},
              "winner": outcome, "winner_player": winner.value,
              "ticks": decisions, "elapsed_seconds": time.perf_counter() - started,
              "totals": totals, "ranges": ranges,
              "averages": {name: {key: value / decisions for key, value in values.items()}
                           for name, values in totals.items()}}
    (directory / f"result-{index + 1:02d}.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Game {index + 1} finished: {outcome}; ticks {decisions}", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-ticks", type=int, default=GameParams().max_ticks)
    parser.add_argument("--output", type=Path, default=Path("log_data/mcts-evaluations/budget-duel"))
    args = parser.parse_args()
    if args.games < 2 or args.games % 2 or args.workers < 1 or args.max_ticks < 0:
        parser.error("games must be positive and even; workers positive; max-ticks nonnegative")
    directory = _new_replay_dir(args.output)
    metadata = {"games": args.games, "seed": args.seed,
                "params": GameParams(max_ticks=args.max_ticks).model_dump(mode="json"),
                "configs": {name: asdict(MCTSConfig(iterations=i, tree_depth=d, rollout_depth=r,
                                                   seed=args.seed))
                            for name, (i, d, r) in BUDGETS.items()},
                "metric_definitions": {
                    "tree_size": "Allocated tree nodes including root; excludes rollout states",
                    "nodes_expanded": "New child tree nodes allocated per search; excludes root",
                    "averages": "Decision-weighted across all games; a fresh tree per decision"}}
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Output: {directory.resolve()}", flush=True)
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(play_game, index, args.seed, directory, args.max_ticks)
                   for index in range(args.games)]
        results = [future.result() for future in as_completed(futures)]
    decisions = sum(result["ticks"] for result in results)
    summary = {"games": sorted(results, key=lambda result: result["game"]),
               "wins": {name: sum(result["winner"] == name for result in results)
                        for name in (*BUDGETS, "draw")},
               "decisions_per_agent": decisions,
               "elapsed_seconds": time.perf_counter() - started,
               "averages": {name: {key: sum(result["totals"][name][key] for result in results) / decisions
                                    for key in METRICS} for name in BUDGETS}}
    (directory / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "games"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
