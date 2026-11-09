<!-- version: agents-aws-v1  draft 2026-11-08 -->
<!-- Created during the split of reproducing_Complexa_paper_Fall2026/AGENTS.md (agents-v6).
     That file contained no AWS content, so nothing was moved here. -->

# GPU execution on AWS

**Nothing has been run on AWS yet, and this file is a placeholder.** It exists so that
`AGENTS_general.md` and `AGENTS_gpu.md` can refer to a backend file by name whichever backend a
run is given.

The connector's AWS runner (`compute/runners/aws.py`) is a stub: every method raises. There is no
AWS runbook, no verified instance type, no quota or credential procedure, and no run on record.

**If you were pointed at this file, you have not been given a working AWS backend.** Say so and
stop rather than inferring a procedure from the Explorer file or from general AWS knowledge. The
cluster facts in `AGENTS_hpc.md` are Slurm facts and do not transfer.

Whoever first runs work on AWS should fill this in to the same shape as `AGENTS_hpc.md`: the
backend's own facts, the constraints that cause silent failures there, how environments are built,
and any survival rule that is specific to it. Two things are known to differ from Explorer and are
already written down in the `gpu-env-build` skill: AWS gives root and runs OCI images rather than
Apptainer, and GPU time is billed per second, so a slow dependency build is not free.
