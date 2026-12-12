#!/usr/bin/env bash
set -euo pipefail


ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
export OMP_NUM_THREADS=${TOURNAMENT_THREADS:-1}
export OPENBLAS_NUM_THREADS=${TOURNAMENT_THREADS:-1}
export MKL_NUM_THREADS=${TOURNAMENT_THREADS:-1}
exec "${PYTHON_BIN:-python3}" "$ROOT/tools/guide_tournament.py" run "$@" --java "${JAVA_BIN:-java}"
