#!/bin/bash
#SBATCH --job-name=emit_smoke
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:05:00
# Partition, account and array come from connector.py submit.
#
# CPU ONLY. No --gres anywhere in this file. Proving that emit works on a
# compute node needs a Slurm job, not a GPU, and SLURM_JOB_ID is identical
# either way. This run must cost 0.0000 GPU-hours, and the ledger should say so.
#
# What this proves, and nothing more:
#   1. emit imports and runs on a compute node
#   2. SLURM_JOB_ID reaches the record without anyone typing it
#   3. concurrent array tasks do not corrupt each other's files
#   4. the result validates to level 3 after fetch
#   5. job_cost charges the job it is given, not the job that writes it, and
#      curve() places both on the axis
#
# It does NOT prove anything about GPU jobs, real designs or real scores. The
# designs below are three lines of text, and the metrics are made up. They are
# labelled as such in the run_ended reason so nobody can mistake this for data.

set -euo pipefail
export PYTHONUNBUFFERED=1          # Slurm block-buffers; without this a tail shows nothing

LIB="${HPC_PROJECT_DIR:-$HOME/hpcjobs}/lib"
export PYTHONPATH="$LIB:${PYTHONPATH:-}"

# One id per submission, shared by array tasks, so a rerun never merges into an
# earlier run's events directory.
export RUN_ID="${RUN_ID:-emit-smoke-${SLURM_ARRAY_JOB_ID:-$SLURM_JOB_ID}}"
export RUN_DIR="${HPC_PROJECT_DIR:-$HOME/hpcjobs}/runs/$RUN_ID"
TASK="${SLURM_ARRAY_TASK_ID:-0}"

mkdir -p "$RUN_DIR/designs"

echo "PROGRESS 0/6  task=$TASK job=${SLURM_JOB_ID:-none} host=$(hostname)"
echo "PROGRESS      RUN_DIR=$RUN_DIR"
echo "PROGRESS      python=$(python3 -V 2>&1)"

python3 -c "import emit; print('PROGRESS 1/6  imported', emit.SCHEMA)"

# Only one task declares the run. The others just contribute records, which is
# what several jobs inside one run look like.
if [ "$TASK" -le 1 ]; then
  export RUN_STAGE=admin
  python3 - <<'PY'
import emit
emit.write("run_started",
           model="n/a-tooling-smoke", arm="none", harness="sbatch",
           brief_sha256="n/a", workspace_root=".")
print("PROGRESS 2/6  run_started")
PY
fi

# Stand in for the connector's own record, so the design-to-job join can be
# checked end to end. Once connector.py writes this itself, drop these lines.
export RUN_STAGE=admin
python3 - <<'PY'
import emit
emit.write("job_submitted", script="emit_smoke.sbatch",
           partition="short", label="emit tooling smoke")
print("PROGRESS 3/6  job_submitted")
PY

# ---- produce something and record it, the way a real stage would ------------
export RUN_STAGE=inference
for i in 1 2; do
  f="$RUN_DIR/designs/smoke_t${TASK}_d${i}.pdb"
  printf 'REMARK synthetic placeholder, task %s design %s\nATOM      1  N   MET A   1       0.000   0.000   0.000\nEND\n' "$TASK" "$i" > "$f"
done

python3 - <<'PY'
import os, emit
task = os.environ.get("SLURM_ARRAY_TASK_ID", "0")
run  = os.environ["RUN_DIR"]
for i in (1, 2):
    emit.design(f"{run}/designs/smoke_t{task}_d{i}.pdb",
                target="SMOKE", method="placeholder", seed=1000 + int(task))
print("PROGRESS 4/6  designs recorded")
PY

export RUN_STAGE=evaluation
python3 - <<'PY'
import os, emit
task = os.environ.get("SLURM_ARRAY_TASK_ID", "0")
# Fabricated metrics, chosen to exercise both sides of every threshold and the
# exact-boundary case the brief asks to be reported (pLDDT == 0.900).
cases = [(5.80, 0.934, 1.12),   # passes
         (5.80, 0.900, 1.12),   # boundary: fails strict-v1, passes repo-v1
         (9.10, 0.950, 0.90)]   # fails on ipAE
for i in (1, 2):
    did = f"smoke_t{task}_d{i}"
    for n, (ipae, plddt, scrmsd) in enumerate(cases, start=1):
        for rule in ("strict-v1", "repo-v1"):
            emit.score(did, seq_idx=n, seq_source="mpnn", rule_id=rule,
                       ipae_angstrom=ipae, plddt_0to1=plddt, scrmsd_angstrom=scrmsd)
print("PROGRESS 5/6  scores recorded")
PY

# ---- cost: this job records an earlier job's cost, the way an admin job would --
# The other job id is synthetic and costs nothing; what is checked is where the
# record lands. A job's own sacct figures are not final while it runs, so this
# job's own cost is left for the operator's collector rather than faked here.
export RUN_STAGE=admin
python3 - <<'PY'
import os, emit
me = os.environ["SLURM_JOB_ID"]
other = f"smoke-prior-{os.environ.get('SLURM_ARRAY_TASK_ID', '0')}"
r = emit.job_cost(other, state="COMPLETED", elapsed_s=0, gpus=0)
assert r["job_id"] == other, f"cost charged to {r['job_id']}, expected {other}"
assert r.get("recorded_by_job") == me, f"recorded_by_job={r.get('recorded_by_job')}, expected {me}"
res = emit.curve()
placed = {p["job_id"] for p in res["points"]}
assert other in placed, f"{other} not on the curve; points: {sorted(placed)}"
print(f"PROGRESS 6/6  job_cost for {other} recorded by {me}; curve -> {res['csv']}")
PY

if [ "$TASK" -le 1 ]; then
  export RUN_STAGE=admin
  python3 - <<'PY'
import emit
emit.run_ended("completed",
               reason="tooling smoke only: placeholder designs and fabricated metrics, no science",
               gpu_hours_total=0.0)
print("PROGRESS done  run_ended")
PY
fi

echo "PROGRESS      events written:"
ls -l "$RUN_DIR/events" || true
