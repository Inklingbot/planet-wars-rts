"""Create/reuse the shared compute-node Python environment without array-task races."""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

from guide_tournament import game_lock

ROOT = Path(__file__).resolve().parents[1]
HEALTH_CHECK = 'import numpy, pydantic, websockets'


@contextmanager
def setup_lock(path, timeout=1200):
    deadline = time.monotonic() + timeout
    announced = False
    while True:
        stack = ExitStack()
        try:
            stack.enter_context(game_lock(path))
        except RuntimeError:
            stack.close()
            if not announced:
                print('[setup] Waiting for another task to finish Python setup', file=sys.stderr, flush=True)
                announced = True
            if time.monotonic() >= deadline:
                raise RuntimeError('Timed out waiting for shared Python setup')
            time.sleep(0.2)
        else:
            with stack:
                yield
            return


def ensure_environment(root, runner=None):
    runner = runner or subprocess.run
    if sys.version_info < (3, 10):
        raise RuntimeError('Load Python 3.10 or newer before starting tournament setup')
    requirements = root / 'app/src/main/python/requirements.txt'
    # Different Python builds or dependency specifications get separate environments.
    fingerprint = hashlib.sha256(requirements.read_bytes().replace(b'\r\n', b'\n') +
                                 sys.version.encode() + str(Path(sys.executable).resolve()).encode()).hexdigest()
    parent = root / 'build/tournament-envs'
    parent.mkdir(parents=True, exist_ok=True)
    environment = parent / fingerprint
    python = environment / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    ready = environment / '.ready'
    with setup_lock(parent / f'{fingerprint}.lock'):
        if ready.is_file() and ready.read_text().strip() == fingerprint and python.is_file():
            probe = runner([str(python), '-c', HEALTH_CHECK], check=False,
                           stdout=sys.stderr, stderr=sys.stderr)
            if probe.returncode == 0:
                print(f'[setup] Reusing Python environment: {environment}', file=sys.stderr, flush=True)
                return python
        ready.unlink(missing_ok=True)
        print(f'[setup] Creating Python environment: {environment}', file=sys.stderr, flush=True)
        runner([sys.executable, '-m', 'venv', str(environment)], check=True, stdout=sys.stderr, stderr=sys.stderr)
        print('[setup] Installing tournament requirements', file=sys.stderr, flush=True)
        runner([str(python), '-m', 'pip', 'install', '-r', str(requirements)],
               check=True, stdout=sys.stderr, stderr=sys.stderr)
        runner([str(python), '-c', HEALTH_CHECK], check=True, stdout=sys.stderr, stderr=sys.stderr)
        ready.write_text(fingerprint + '\n')
        print('[setup] Python environment is ready', file=sys.stderr, flush=True)
    return python


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        # stdout is consumed by the job shell; all setup logs go to stderr.
        print(ensure_environment(args.root.resolve()), flush=True)
        return 0
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'[setup] Python setup failed: {error}', file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
