#!/bin/bash -l
#SBATCH --job-name=guide-tournament
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --nodes=1
#SBATCH --mem-per-cpu=4096M
#SBATCH --mail-user=tom.esplin@gmail.com   # email address
#SBATCH --mail-type=END
#SBATCH --mail-type=FAIL

set -euo pipefail
# Submit through submit_guide_tournament.sh, which sets the array and log locations.
# Slurm spools this script elsewhere; --chdir supplies the real working directory.
if [[ -n "${SLURM_JOB_ID:-}" ]]; then
    ROOT=${3:-$PWD}
else
    ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
fi
source "$ROOT/scripts/tournament_logging.sh"
tournament_init_logging guide_tournament.slurm.sh
cd -- "$ROOT"
tournament_log "SETUP root=$ROOT task=${SLURM_ARRAY_TASK_ID:?Submit this as a job array}"
: "${1:?Tournament directory is required}"
: "${2:?Shard count is required}"
tournament_log "SETUP tournament=$1 shard_count=$2"

# Put your site's module-load commands here, or export TOURNAMENT_MODULES before submission.
# Module names are cluster-specific. The login shell above initializes the module command.
if [[ -n "${TOURNAMENT_MODULES:-}" ]]; then
    type module >/dev/null 2>&1 || { echo '[setup] The module command is unavailable' >&2; exit 1; }
    read -r -a MODULES <<< "$TOURNAMENT_MODULES"
    tournament_step module load "${MODULES[@]}"
fi
source .venv/bin/activate
gradle_cache_dir=$(mktemp -d "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}/guide-gradle.XXXXXXXX") || exit 1
export GRADLE_USER_HOME="$gradle_cache_dir"
bash gradlew --offline :app:shadowJar
exec bash "$ROOT/scripts/run_guide_tournament.sh" "$1" \

BASE_PYTHON=${TOURNAMENT_BASE_PYTHON:-python3}
command -v "$BASE_PYTHON" >/dev/null || { echo "[setup] Python not found: $BASE_PYTHON" >&2; exit 1; }
command -v "${JAVA_BIN:-java}" >/dev/null || { echo '[setup] Load Java 21 in the module section above' >&2; exit 1; }
tournament_step "${JAVA_BIN:-java}" -version

# All tasks share one versioned environment. The helper serializes creation/install.
PYTHON_BIN=$(tournament_step "$BASE_PYTHON" -u "$ROOT/tools/setup_tournament_env.py" --root "$ROOT")
export PYTHON_BIN
VIRTUAL_ENV=$(dirname -- "$(dirname -- "$PYTHON_BIN")")
export VIRTUAL_ENV
export PATH="$(dirname -- "$PYTHON_BIN"):$PATH"
tournament_log "SETUP ready python=$PYTHON_BIN virtual_env=$VIRTUAL_ENV"
tournament_exec bash "$ROOT/scripts/run_guide_tournament.sh" "$1" \
    --shard-index "${SLURM_ARRAY_TASK_ID:?Submit this as a job array}" --shard-count "$2"
