#!/bin/bash -l
#SBATCH --job-name=guide-tournament-merge
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --nodes=1
#SBATCH --mem-per-cpu=4096M

set -euo pipefail
# Slurm spools this script, so the submitter passes the actual checkout root.
ROOT=${2:?Checkout root is required}
DIRECTORY=${1:?Tournament directory is required}
source "$ROOT/scripts/tournament_logging.sh"
tournament_init_logging merge_guide_tournament.slurm.sh
cd -- "$ROOT"

if [[ -n "${TOURNAMENT_MODULES:-}" ]]; then
    type module >/dev/null 2>&1 || { tournament_log 'The module command is unavailable'; exit 1; }
    read -r -a MODULES <<< "$TOURNAMENT_MODULES"
    tournament_step module load "${MODULES[@]}"
fi
PYTHON_BIN=${PYTHON_BIN:-"$ROOT/.venv/bin/python"}
[[ -x "$PYTHON_BIN" ]] || { tournament_log "Prepared Python not found: $PYTHON_BIN"; exit 1; }
command -v flock >/dev/null || { tournament_log 'flock is required to serialize report generation'; exit 1; }

# Resubmissions can leave multiple merge jobs queued for one tournament.
# Serialize their entire report generation to protect summary.tmp and the CSVs.
tournament_log "Waiting for merge lock: $DIRECTORY/.aggregate.lock"
exec 9> "$DIRECTORY/.aggregate.lock"
flock -x 9
tournament_log "Aggregating completed games in $DIRECTORY"
tournament_exec "$PYTHON_BIN" -u "$ROOT/tools/guide_tournament.py" aggregate "$DIRECTORY"
