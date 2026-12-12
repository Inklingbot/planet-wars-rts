#!/bin/bash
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
    ROOT=$PWD
else
    ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
fi
cd -- "$ROOT"
if [[ -n "${TOURNAMENT_ENV:-}" ]]; then
    # User-managed file containing cluster-specific module loads / venv activation.
    source "$TOURNAMENT_ENV"
fi
source .venv/bin/activate
gradle_cache_dir=$(mktemp -d "${SLURM_TMPDIR:-${TMPDIR:-/tmp}}/guide-gradle.XXXXXXXX") || exit 1
export GRADLE_USER_HOME="$gradle_cache_dir"
bash gradlew --offline :app:shadowJar
exec bash "$ROOT/scripts/run_guide_tournament.sh" "$1" \
    --shard-index "${SLURM_ARRAY_TASK_ID:?Submit this as a job array}" --shard-count "$2"
