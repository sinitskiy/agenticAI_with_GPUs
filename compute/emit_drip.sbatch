#!/bin/bash
#SBATCH --job-name=emit_drip
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:12:00
# Partition and account come from connector.py submit.
#
# CPU ONLY. Same contract as emit_smoke.sbatch: placeholder designs, fabricated
# metrics, zero GPU-hours. The only difference is pace — this one spreads its
# records over several minutes so a polling loop has something to show while it
# is still running. emit_smoke finishes in six seconds, which is correct for a
# tooling check and useless for watching.
#
# NOT SCIENCE. The designs are three lines of text and the metrics are invented.
# run_ended says so, so no reader can mistake this for data.

set -euo pipefail
export PYTHONUNBUFFERED=1

LIB="${HPC_PROJECT_DIR:-$HOME/hpcjobs}/lib"
export PYTHONPATH="$LIB:${PYTHONPATH:-}"

export RUN_ID="${RUN_ID:-emit-drip}"
export RUN_DIR="${HPC_PROJECT_DIR:-$HOME/hpcjobs}/runs/$RUN_ID"
BATCHES="${BATCHES:-6}"          # how many rounds
GAP="${GAP:-45}"                 # seconds between rounds

mkdir -p "$RUN_DIR/designs"
echo "PROGRESS start job=${SLURM_JOB_ID:-none} host=$(hostname) batches=$BATCHES gap=${GAP}s"

export RUN_STAGE=admin
python3 - <<'PY'
import emit
emit.write("run_started", model="n/a-tooling-drip", arm="none", harness="sbatch",
           brief_sha256="n/a", workspace_root=".")
emit.write("job_submitted", script="emit_drip.sbatch",
           partition="short", label="emit drip, watchable")
print("PROGRESS run_started")
PY

# One round = two designs, scored, then clustered. Clustering matters: without
# cluster records the curve can only show raw successes, and raw ranks the
# methods backwards (216 raw vs 5 unique on TrkA in the Oct 7 run).
for b in $(seq 1 "$BATCHES"); do
  export RUN_STAGE=inference
  for i in 1 2; do
    f="$RUN_DIR/designs/drip_b${b}_d${i}.pdb"
    printf 'REMARK synthetic placeholder, batch %s design %s\nATOM      1  N   MET A   1       0.000   0.000   0.000\nEND\n' "$b" "$i" > "$f"
  done

  B="$b" python3 - <<'PY'
import os, emit
b = os.environ["B"]
run = os.environ["RUN_DIR"]
for i in (1, 2):
    emit.design(f"{run}/designs/drip_b{b}_d{i}.pdb",
                target="SMOKE", method="placeholder", seed=2000 + int(b) * 10 + i)
print(f"PROGRESS batch {b}: designs")
PY

  export RUN_STAGE=evaluation
  B="$b" python3 - <<'PY'
import os, emit
b = os.environ["B"]
# design 1 passes every criterion, design 2 fails on ipAE. One success per
# batch, so the curve climbs by a known amount and a wrong total is obvious.
cases = {1: (5.80, 0.934, 1.12), 2: (9.10, 0.950, 0.90)}
for i, (ipae, plddt, scrmsd) in cases.items():
    emit.score(f"drip_b{b}_d{i}", seq_idx=1, seq_source="mpnn", rule_id="strict-v1",
               ipae_angstrom=ipae, plddt_0to1=plddt, scrmsd_angstrom=scrmsd)
print(f"PROGRESS batch {b}: scores")
PY

  B="$b" python3 - <<'PY'
import os, emit
b = os.environ["B"]
# Both designs of a batch collapse into one cluster, so unique < raw and the
# two series on the chart are visibly different.
emit.write("cluster", cluster_id=f"drip_c{b}",
           members=[f"drip_b{b}_d1", f"drip_b{b}_d2"],
           method="placeholder-identity", threshold=1.0,
           compared_structurally=False)
print(f"PROGRESS batch {b}: cluster")
PY

  [ "$b" -lt "$BATCHES" ] && sleep "$GAP"
done

export RUN_STAGE=admin
python3 - <<'PY'
import emit
emit.run_ended("completed",
               reason="tooling drip only: placeholder designs and fabricated metrics, no science",
               gpu_hours_total=0.0)
print("PROGRESS run_ended")
PY

echo "PROGRESS done; events:"
ls -l "$RUN_DIR/events" || true
