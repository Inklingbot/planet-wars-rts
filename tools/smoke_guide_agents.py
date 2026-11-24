"""Smoke guide agents in isolated processes; save successes AND failures as JSON.

Build JVM classes first with gradlew :app:writeGuideClasspath. Python dependencies
are the normal repo requirements plus numpy. No downloads happen in this script.
"""
import argparse
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / 'app/src/main/python'
sys.path.insert(0, str(PYTHON))


def rejection_reason(state, player, action):
    """Match the engine's rejection precedence, without changing the live state."""
    s, d = action.source_planet_id, action.destination_planet_id
    if not 0 <= s < len(state.planets):
        return 'invalid_source_planet'
    if not 0 <= d < len(state.planets):
        return 'invalid_destination_planet'
    if not math.isfinite(action.num_ships):
        return 'non_finite_ship_count'
    if action.num_ships <= 0:
        return 'non_positive_ship_count'
    source = state.planets[s]
    if source.owner != player:
        return 'source_not_owned'
    if source.transporter is not None:
        return 'transporter_already_active'
    if source.n_ships < action.num_ships:
        return 'insufficient_ships'
    return None


def smoke_python(agent_id, ticks):
    from agents.guide_catalog import create_agent
    from core.forward_model import ForwardModel
    from core.game_state import Action, GameParams, Player
    from core.game_state_factory import GameStateFactory
    import numpy as np
    random.seed(2026)
    np.random.seed(2026)
    start = time.perf_counter()
    result = dict(id=agent_id, runtime='python', status='passed', calls=0, launches=0, rejectedOrders=0,
                  rejectionReasons={}, rejections=[])
    try:
        agent = create_agent(agent_id)
        for player in (Player.Player1, Player.Player2):
            params = GameParams(num_planets=6, max_ticks=1000)
            agent.prepare_to_play_as(player, params, 'guide-smoke')
            state = GameStateFactory(params).create_game()
            # Include affordable attacks; default maps can leave greedy bots idle.
            for planet in state.planets:
                planet.n_ships = 150.0 if planet.owner == player else (4.0 if planet.owner == Player.Neutral else 30.0)
            model = ForwardModel(state, params)
            for _ in range(ticks):
                before = state.model_copy(deep=True)
                action = agent.get_action(state)
                assert isinstance(action, Action), f'Expected Action, got {type(action)}'
                assert state == before, 'Agent changed the live game state'
                assert math.isfinite(action.num_ships), 'Non-finite action'
                result['calls'] += 1
                if action != Action.do_nothing():
                    s, d = action.source_planet_id, action.destination_planet_id
                    reason = rejection_reason(state, player, action)
                    result['launches' if reason is None else 'rejectedOrders'] += 1
                    if reason:
                        result['rejectionReasons'][reason] = result['rejectionReasons'].get(reason, 0) + 1
                        event = dict(tick=state.game_tick, player=player.value, reason=reason,
                                     action=action.model_dump(by_alias=True, mode='json'))
                        if 0 <= s < len(state.planets):
                            source = state.planets[s]
                            event.update(sourceOwner=source.owner.value, sourceShips=source.n_ships,
                                         sourceTransporterActive=source.transporter is not None)
                        result['rejections'].append(event)
                # A scripted enemy fleet exercises policies that react to incoming ships.
                enemy_action = Action.do_nothing()
                if state.game_tick == 0:
                    enemy = next(p for p in state.planets if p.owner == player.opponent())
                    target = next(p for p in state.planets if p.owner == player)
                    enemy_action = Action(player_id=player.opponent(), source_planet_id=enemy.id,
                                          destination_planet_id=target.id, num_ships=10.0)
                model.step({player: action, player.opponent(): enemy_action})
                assert all(math.isfinite(p.n_ships) and p.n_ships >= 0 for p in state.planets)
            for phase in (350, 850):
                copy = state.model_copy(deep=True)
                copy.game_tick = phase
                action = agent.get_action(copy)
                assert isinstance(action, Action) and math.isfinite(action.num_ships)
                result['calls'] += 1
            agent.process_game_over(state.model_copy(deep=True))
    except Exception:
        result.update(status='failed', error=traceback.format_exc())
    result['seconds'] = time.perf_counter() - start
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', choices=('python', 'jvm', 'all'), default='all')
    parser.add_argument('--agent', help='One catalog ID; default is all agents')
    parser.add_argument('--previous-rejections', type=Path, help='Only rerun entries with rejections in this report')
    parser.add_argument('--ticks', type=int, default=12)
    parser.add_argument('--require-legal-actions', action='store_true',
                        help='Fail entries that emit any rejected live-game orders')
    parser.add_argument('--require-active-play', action='store_true',
                        help='Require an accepted launch, except for passive/do-nothing baselines')
    parser.add_argument('--timeout', type=int, default=90, help='Seconds per bot process')
    parser.add_argument('--java', default='java')
    parser.add_argument('--report', type=Path, default=ROOT / 'build/guide-smoke.json')
    parser.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.ticks <= 0:
        parser.error('--ticks must be positive')
    if args.child:
        result = smoke_python(args.agent, args.ticks)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2), encoding='utf-8')
        return int(result['status'] != 'passed')
    jobs = []
    selected = None
    if args.previous_rejections:
        selected = {(r['runtime'], r['id']) for r in json.loads(args.previous_rejections.read_text()) if r.get('rejectedOrders', 0)}
    output_dir = ROOT / 'build/guide-smoke'
    output_dir.mkdir(parents=True, exist_ok=True)
    if args.runtime in ('all', 'python'):
        from agents.guide_catalog import agent_ids
        for agent_id in ([args.agent] if args.agent else agent_ids()):
            if selected is not None and ('python', agent_id) not in selected:
                continue
            report = output_dir / f'python-{agent_id}.json'
            jobs.append(('python', agent_id, report, [sys.executable, __file__, '--child', '--agent', agent_id,
                         '--ticks', str(args.ticks), '--report', str(report)]))
    if args.runtime in ('all', 'jvm'):
        classpath_path = ROOT / 'build/guide-classpath.txt'
        if not classpath_path.exists():
            parser.error('Run gradlew :app:writeGuideClasspath first')
        classpath = classpath_path.read_text()
        base = [args.java, '-Xmx768m', '-cp', classpath, 'games.planetwars.runners.RunGuideAgentsKt']
        ids = subprocess.run(base + ['--list'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        for agent_id in ([args.agent] if args.agent else ids):
            if selected is not None and ('jvm', agent_id) not in selected:
                continue
            report = output_dir / f'jvm-{agent_id}.json'
            jobs.append(('jvm', agent_id, report, base + ['--agent', agent_id, '--ticks', str(args.ticks), '--report', str(report)]))
    results = []
    for runtime, agent_id, report, command in jobs:
        start = time.perf_counter()
        report.unlink(missing_ok=True)
        try:
            completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                       encoding='utf-8', errors='replace', timeout=args.timeout)
            (output_dir / f'{runtime}-{agent_id}.log').write_text(completed.stdout + completed.stderr, encoding='utf-8')
            if report.exists():
                data = json.loads(report.read_text(encoding='utf-8'))
                result = data[0] if isinstance(data, list) else data
                if completed.returncode and result['status'] == 'passed':
                    result.update(status='failed', error=f'Process exit code {completed.returncode}')
            else:
                result = dict(id=agent_id, status='failed', error=completed.stderr[-4000:])
        except subprocess.TimeoutExpired:
            result = dict(id=agent_id, status='failed', error=f'Timed out after {args.timeout}s')
        result.update(runtime=runtime, wallSeconds=round(time.perf_counter() - start, 3))
        if args.require_legal_actions and result.get('rejectedOrders', 0):
            result.update(status='failed', error=f'{result["rejectedOrders"]} rejected live-game orders')
        if (args.require_active_play and result['status'] == 'passed' and not result.get('launches', 0)
                and (runtime, agent_id) not in {('python', 'passive'), ('jvm', 'do-nothing')}):
            result.update(status='failed', error='No accepted launch; useful non-passive play unverified')
        results.append(result)
        print(f'{runtime:6} {agent_id:24} {result["status"]:6} {result["wallSeconds"]:7.3f}s', flush=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    print(f'{sum(r["status"] == "passed" for r in results)}/{len(results)} passed; {args.report}')
    return int(any(r['status'] != 'passed' for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
