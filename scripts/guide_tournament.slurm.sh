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
command -v "${JAVA_BIN:-java}" >/dev/null || { tournament_log 'Java not found. Resubmit using submit_guide_tournament.sh to prepare Java 21.'; exit 1; }
JAVA_VERSION=$("${JAVA_BIN:-java}" -version 2>&1) || { tournament_log "$JAVA_VERSION"; exit 1; }
tournament_log "$JAVA_VERSION"
if [[ ! $JAVA_VERSION =~ version[[:space:]]+\"([0-9]+) || ${BASH_REMATCH[1]:-0} -lt 21 ]]; then
    tournament_log 'Java 21 or newer is required. Unset JAVA_BIN and resubmit using submit_guide_tournament.sh to let Gradle prepare Java 21.'
    exit 1
fi

# Compute nodes may have no internet. Prepare dependencies once on a login/build
# node; never create environments, install packages, or rebuild the JAR here.
PYTHON_BIN=${PYTHON_BIN:-"$ROOT/.venv/bin/python"}
command -v "$PYTHON_BIN" >/dev/null || {
    tournament_log "Python not found: $PYTHON_BIN. Prepare .venv on a login/build node or export PYTHON_BIN."
    exit 1
}
tournament_log "SETUP checking prepared Python environment: $PYTHON_BIN (no installation)"
if PYTHON_BIN=$(tournament_step "$PYTHON_BIN" -u -c '
import sys
if sys.version_info < (3, 10):
    raise RuntimeError("Tournament requires Python 3.10 or newer")
import sqlalchemy, trueskill, git, yaml, requests, websockets, pydantic, dotenv, numpy
print(sys.executable)
'); then
    :
else
    status=$?
    tournament_log "Python environment check failed. Install app/src/main/python/requirements.txt into the selected environment on a login/build node, then resubmit."
    exit "$status"
fi
export PYTHON_BIN
VIRTUAL_ENV=$(dirname -- "$(dirname -- "$PYTHON_BIN")")
export VIRTUAL_ENV
export PATH="$(dirname -- "$PYTHON_BIN"):$PATH"
tournament_log "SETUP ready python=$PYTHON_BIN virtual_env=$VIRTUAL_ENV"
tournament_exec bash "$ROOT/scripts/run_guide_tournament.sh" "$1" \
    --shard-index "${SLURM_ARRAY_TASK_ID:?Submit this as a job array}" --shard-count "$2"
