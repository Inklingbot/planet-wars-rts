"""Frozen, resumable guide-bot round robin; identical CLI on Windows and Slurm."""
import argparse
from contextlib import contextmanager
import csv
import hashlib
from importlib.metadata import version
import itertools
import json
import math
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
WORKER = 'games.planetwars.runners.RunGuideTournamentGameKt'
EXPERIMENTAL_AGENTS = {'python:local-mcts'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def atomic_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_bytes(canonical(value) + b'\n')
    os.replace(temporary, path)


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def source_hashes():
    paths = sorted((ROOT / 'app/src/main/python').rglob('*.py'))
    paths += [ROOT / 'tools' / p for p in ('guide_tournament.py', 'guide_python_server.py', 'guide-agent-selection.json')]
    return {p.relative_to(ROOT).as_posix(): digest(p.read_bytes().replace(b'\r\n', b'\n')) for p in paths}


def games(manifest, pair=None):
    for index, (a, b) in enumerate(manifest['pairings']):
        if pair is not None and pair != index:
            continue
        for map_index, seed in enumerate(manifest['seeds']):
            for side, (p1, p2) in enumerate(((a, b), (b, a))):
                yield dict(id=f'p{index:04d}-m{map_index}-s{side}', pair=index,
                           seed=seed, p1=p1, p2=p2)


def shard_games(manifest, selected, index, count):
    """Map sharding keeps side-swapped games together while spreading a single matchup."""
    unit = manifest.get('settings', {}).get('shardUnit', 'pair')
    for ordinal, game in enumerate(games(manifest)):
        owner = ordinal // 2 if unit == 'map' else game['pair']
        if game['pair'] in selected and owner % count == index:
            yield game


def read_manifest(directory):
    envelope = load(directory / 'manifest.json')
    manifest = envelope['manifest']
    if digest(canonical(manifest)) != envelope['sha256']:
        raise ValueError('Manifest checksum mismatch')
    return manifest, envelope['sha256']


def runtime_info():
    return dict(python=platform.python_version(), platform=platform.platform(),
                packages={p: version(p) for p in ('numpy', 'pydantic', 'websockets')})


def create_manifest(args):
    jar = args.jar.resolve()
    if not jar.is_file():
        raise ValueError('Build :app:shadowJar first; supply --jar if needed')
    catalog = load(ROOT / 'tools/guide-agent-selection.json')
    roster = sorted(f'{runtime}:{bot}' for runtime, ids in catalog.items() for bot in ids)
    if args.agents:
        selected = args.agents.split(',')
        if len(selected) != len(set(selected)) or set(selected) - (set(roster) | EXPERIMENTAL_AGENTS):
            raise ValueError('Roster must contain unique, runtime-qualified catalog IDs')
        roster = sorted(selected)
    if len(roster) < 2:
        raise ValueError('At least two entries are required')
    if args.games_per_pair <= 0 or args.games_per_pair % 2:
        raise ValueError('--games-per-pair must be positive and even')
    if args.planets < 2 or args.planets % 2 or args.max_ticks <= 0:
        raise ValueError('Use an even planet count >= 2 and a positive tick limit')
    if min(args.action_ms, args.startup_ms, args.game_seconds, args.heap_mb) <= 0:
        raise ValueError('Time and memory limits must be positive')
    manifest = dict(schema=1, roster=roster, pairings=list(map(list, itertools.combinations(roster, 2))),
                    seeds=[args.seed + i for i in range(args.games_per_pair // 2)],
                    settings=dict(planets=args.planets, maxTicks=args.max_ticks, partial=args.partial,
                                  actionMillis=args.action_ms, startupMillis=args.startup_ms,
                                  gameSeconds=args.game_seconds, heapMb=args.heap_mb, replay=not args.no_replay),
                    artifacts=dict(jar=digest(jar.read_bytes()), sources=source_hashes()),
                    creator=runtime_info())
    if args.shard_unit != 'pair':
        manifest['settings']['shardUnit'] = args.shard_unit
    if 'python:local-mcts' in roster:
        if (min(args.mcts_iterations, args.mcts_tree_depth) < 1 or args.mcts_rollout_depth < 0
                or not math.isfinite(args.mcts_time_limit) or args.mcts_time_limit <= 0):
            raise ValueError('Invalid MCTS budget: positive iterations/tree depth/time limit and nonnegative rollout depth required')
        if args.mcts_time_limit * 1000 >= args.action_ms:
            raise ValueError('MCTS soft deadline must be below the hard --action-ms timeout; allow margin for iteration overruns')
        manifest['settings']['mctsConfig'] = dict(iterations=args.mcts_iterations,
            tree_depth=args.mcts_tree_depth, rollout_depth=args.mcts_rollout_depth,
            time_limit_seconds=args.mcts_time_limit, seed=args.mcts_seed)
    args.directory.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents accidentally replacing a tournament's rules.
    with (args.directory / 'manifest.json').open('x', encoding='utf-8') as stream:
        json.dump(dict(sha256=digest(canonical(manifest)), manifest=manifest), stream, indent=2)
        stream.write('\n')
    print(f"Saved {len(roster)} entries, {len(manifest['pairings'])} pairings, {sum(1 for _ in games(manifest))} games")


@contextmanager
def game_lock(path):
    # The lock file remains; kernel locks release automatically on crash or cancellation.
    with path.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0)
            if not stream.read(1):
                stream.write(b'0'); stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError(f'Another worker owns {path.parent.name}') from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError(f'Another worker owns {path.parent.name}') from exc
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0); msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def valid_result(result, game, manifest_hash):
    if result.get('game') != game or result.get('manifestHash') != manifest_hash:
        raise ValueError(f"Result identity mismatch: {game['id']}")
    status, winner = result.get('status'), result.get('winner')
    if status not in ('completed', 'forfeit') or winner not in (game['p1'], game['p2'], None):
        raise ValueError(f"Unfinished or invalid result: {game['id']}")
    if status == 'forfeit' and (winner is None or result.get('faultPlayer') not in (game['p1'], game['p2'])
                                 or result['faultPlayer'] == winner):
        raise ValueError('Invalid forfeit')


def stop(process):
    if process.poll() is not None:
        return
    if os.name == 'nt':
        process.terminate()
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        if os.name == 'nt':
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()


def start(command, cwd, logfile):
    return subprocess.Popen(command, cwd=cwd, stdout=logfile, stderr=subprocess.STDOUT,
                            start_new_session=os.name != 'nt')


def play_game(args, manifest, manifest_hash, game, directory):
    started = time.monotonic()
    game_directory = directory
    directory = game_directory / f'attempt-{time.time_ns()}'
    directory.mkdir()
    processes, logs = [], []
    ports = {}
    settings = manifest['settings']
    try:
        for slot, name in enumerate((game['p1'], game['p2'])):
            runtime, bot = name.split(':', 1)
            if runtime != 'python':
                continue
            ready = directory / f'ready-{slot}.json'
            ready.unlink(missing_ok=True)
            log = (directory / f'python-{slot}.log').open('w', encoding='utf-8')
            logs.append(log)
            command = [sys.executable, '-u', str(ROOT / 'tools/guide_python_server.py'), bot, str(ready)]
            if bot == 'local-mcts':
                config_path = directory / 'mcts-config.json'
                atomic_json(config_path, settings['mctsConfig'])
                command += ['--mcts-config', str(config_path)]
            process = start(command, directory, log)
            processes.append(process)
            deadline = time.monotonic() + settings['startupMillis'] / 1000
            while not ready.exists():
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f'Python server failed to start: {name}; see {log.name}')
                time.sleep(0.05)
            ports[str(slot)] = load(ready)['port']
        spec = dict(game=game, settings=settings, manifestHash=manifest_hash, ports=ports)
        atomic_json(directory / 'spec.json', spec)
        output = directory / 'worker-result.json'
        output.unlink(missing_ok=True)
        log = (directory / 'game.log').open('w', encoding='utf-8')
        logs.append(log)
        command = [args.java, f"-Xmx{settings['heapMb']}m", '-XX:ActiveProcessorCount=1',
                   '-cp', str(args.jar.resolve()), WORKER, str(directory / 'spec.json'), str(output)]
        process = start(command, directory, log)
        processes.append(process)
        try:
            exit_code = process.wait(timeout=settings['gameSeconds'])
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Game wall-time expired; incomplete game left for retry, no bot blamed') from exc
        if exit_code != 0 or not output.exists():
            raise RuntimeError(f'Game worker failed (exit {exit_code}); see {log.name}')
        result = load(output)
        valid_result(result, game, manifest_hash)
        result['runtime'] = runtime_info()
        result['wallSeconds'] = time.monotonic() - started
        result['job'] = {k: os.environ[k] for k in ('SLURM_JOB_ID', 'SLURM_ARRAY_TASK_ID') if k in os.environ}
        result['artifacts'] = directory.name
        atomic_json(game_directory / 'result.json', result)
        return result
    finally:
        for process in reversed(processes):
            stop(process)
        for log in logs:
            log.close()


def select_pairs(text, count):
    if text is None:
        return set(range(count))
    result = set()
    for item in text.split(','):
        bounds = [int(s) for s in item.split('-')]
        if len(bounds) == 1:
            result.add(bounds[0])
        elif len(bounds) == 2 and bounds[0] <= bounds[1]:
            result.update(range(bounds[0], bounds[1] + 1))
        else:
            raise ValueError('Use comma-separated pair indices/ranges, e.g. 0,3-5')
    if not result or min(result) < 0 or max(result) >= count:
        raise ValueError('Pair index outside schedule')
    return result


def run(args):
    args.directory = args.directory.resolve()
    manifest, manifest_hash = read_manifest(args.directory)
    if digest(args.jar.read_bytes()) != manifest['artifacts']['jar'] or source_hashes() != manifest['artifacts']['sources']:
        raise ValueError('Code or JAR differs from the frozen schedule; use original artifacts or a new tournament directory')
    listed = subprocess.run([args.java, '-cp', str(args.jar.resolve()), WORKER, '--list'],
                            capture_output=True, text=True, timeout=60, check=True).stdout.splitlines()
    if not {bot.split(':', 1)[1] for bot in manifest['roster'] if bot.startswith('jvm:')} <= set(listed):
        raise ValueError('JAR does not contain the requested JVM roster')
    if args.shard_count <= 0 or not 0 <= args.shard_index < args.shard_count:
        raise ValueError('Invalid shard index/count')
    selected = select_pairs(args.pairs, len(manifest['pairings']))
    failures, executed = 0, 0
    for game in shard_games(manifest, selected, args.shard_index, args.shard_count):
        directory = args.directory / 'games' / game['id']
        directory.mkdir(parents=True, exist_ok=True)
        with game_lock(directory / '.lock'):
            result_path = directory / 'result.json'
            if result_path.exists():
                valid_result(load(result_path), game, manifest_hash)
                continue
            for attempt in range(args.retries + 1):
                try:
                    result = play_game(args, manifest, manifest_hash, game, directory)
                    print(f"{game['id']} {result['status']} winner={result['winner']} ({result['seconds']:.2f}s)", flush=True)
                    break
                except (OSError, ValueError, RuntimeError) as exc:
                    atomic_json(directory / f'infra-{time.time_ns()}.json', dict(error=str(exc), attempt=attempt))
                    print(f"{game['id']} infrastructure error: {exc}", file=sys.stderr, flush=True)
                    if attempt == args.retries:
                        failures += 1
            executed += 1
            if args.limit is not None and executed >= args.limit:
                return int(failures > 0)
    return int(failures > 0)


def aggregate(args):
    manifest, manifest_hash = read_manifest(args.directory)
    rows = {name: dict(agent=name, played=0, wins=0, draws=0, losses=0, points=0.0,
                       forfeits=0, rejectedOrders=0, actionCalls=0, actionMillis=0.0) for name in manifest['roster']}
    completed, missing = [], []
    matrix = {a: {} for a in rows}
    for game in games(manifest):
        path = args.directory / 'games' / game['id'] / 'result.json'
        if not path.exists():
            missing.append(game['id']); continue
        result = load(path)
        valid_result(result, game, manifest_hash)
        completed.append(result)
        for player in (game['p1'], game['p2']):
            opponent = game['p2'] if player == game['p1'] else game['p1']
            row = rows[player]
            win = result['winner'] == player
            draw = result['winner'] is None
            points = 1.0 if win else 0.5 if draw else 0.0
            row['played'] += 1; row['wins'] += int(win); row['draws'] += int(draw)
            row['losses'] += int(not win and not draw); row['points'] += points
            row['forfeits'] += int(result.get('faultPlayer') == player)
            for field in ('rejectedOrders', 'actionCalls', 'actionMillis'):
                row[field] += result.get(field, {}).get(player, 0)
            matchup = matrix[player].setdefault(opponent, dict(played=0, points=0.0))
            matchup['played'] += 1; matchup['points'] += points
    standings = sorted(rows.values(), key=lambda r: (-r['points'], -r['wins'], r['agent']))
    report = dict(completed=len(completed), remaining=len(missing), standings=standings, matchups=matrix,
                  missingGames=missing, missingPairs=sorted({int(i[1:5]) for i in missing}))
    atomic_json(args.directory / 'summary.json', report)
    with (args.directory / 'standings.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(standings[0]))
        writer.writeheader(); writer.writerows(standings)
    with (args.directory / 'games.jsonl').open('w', encoding='utf-8') as stream:
        for result in completed:
            stream.write(json.dumps(result) + '\n')
    lines = [f"Completed: {len(completed)}; remaining: {len(missing)}", '',
             '| Agent | Played | W | D | L | Points | Forfeits | Rejected |', '|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in standings:
        lines.append(f"| {r['agent']} | {r['played']} | {r['wins']} | {r['draws']} | {r['losses']} | {r['points']:g} | {r['forfeits']} | {r['rejectedOrders']} |")
    (args.directory / 'standings.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(lines[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    default_jar = ROOT / 'app/build/libs/client-server.jar'
    plan = commands.add_parser('plan', help='Create a frozen manifest; never starts games')
    plan.add_argument('directory', type=Path)
    plan.add_argument('--jar', type=Path, default=default_jar)
    plan.add_argument('--agents', help='Optional comma-separated subset, e.g. jvm:greedy,python:greedy')
    plan.add_argument('--games-per-pair', type=int, default=10)
    plan.add_argument('--seed', type=int, default=20261130)
    plan.add_argument('--planets', type=int, default=20)
    plan.add_argument('--max-ticks', type=int, default=2000)
    plan.add_argument('--partial', action='store_true')
    plan.add_argument('--action-ms', type=int, default=2000)
    plan.add_argument('--startup-ms', type=int, default=30000)
    plan.add_argument('--game-seconds', type=int, default=1200)
    plan.add_argument('--heap-mb', type=int, default=1024)
    plan.add_argument('--no-replay', action='store_true')
    plan.add_argument('--shard-unit', choices=('pair', 'map'), default='pair',
                      help='Use map to parallelize games within a single matchup; paired seats stay together')
    plan.add_argument('--mcts-iterations', type=int, default=128)
    plan.add_argument('--mcts-tree-depth', type=int, default=20)
    plan.add_argument('--mcts-rollout-depth', type=int, default=20)
    plan.add_argument('--mcts-time-limit', type=float, default=0.2, help='Local MCTS soft seconds per decision')
    plan.add_argument('--mcts-seed', type=int, default=42)
    worker = commands.add_parser('run', help='Execute selected unfinished games')
    worker.add_argument('directory', type=Path)
    worker.add_argument('--jar', type=Path, default=default_jar)
    worker.add_argument('--java', default='java')
    worker.add_argument('--pairs', help='Zero-based pairing indices/ranges')
    worker.add_argument('--shard-index', type=int, default=0)
    worker.add_argument('--shard-count', type=int, default=1)
    worker.add_argument('--limit', type=int, help='Maximum unfinished games to attempt (for a pilot)')
    worker.add_argument('--retries', type=int, default=1)
    summary = commands.add_parser('aggregate', help='Build reports from validated completed games')
    summary.add_argument('directory', type=Path)
    args = parser.parse_args()
    if args.command == 'run' and (args.retries < 0 or (args.limit is not None and args.limit <= 0)):
        parser.error('Retries must be nonnegative and limit must be positive')
    try:
        return {'plan': create_manifest, 'run': run, 'aggregate': aggregate}[args.command](args) or 0
    except (ValueError, RuntimeError, OSError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    def terminate(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, terminate)
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print('Interrupted; completed results retained, unfinished game can resume', file=sys.stderr)
        raise SystemExit(130)
