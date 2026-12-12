#!/usr/bin/env bash
set -euo pipefail


ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
source "$ROOT/scripts/tournament_logging.sh"
tournament_init_logging run_guide_tournament.sh
export OMP_NUM_THREADS=${TOURNAMENT_THREADS:-1}
export OPENBLAS_NUM_THREADS=${TOURNAMENT_THREADS:-1}
export MKL_NUM_THREADS=${TOURNAMENT_THREADS:-1}
tournament_exec "${PYTHON_BIN:-python3}" -u "$ROOT/tools/guide_tournament.py" run "$@" --java "${JAVA_BIN:-java}"
