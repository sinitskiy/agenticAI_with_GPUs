<!-- version: agents-explorer-v1  draft 2026-12-07 -->
<!-- Split from agents-hpc-v2 (manually edited by AVS) for plans/subtasks13.md item 4. Specific to the
     Explorer HPC cluster at Northeastern University. Carried text is unchanged. -->

# The Explorer HPC cluster

Read `AGENTS_hpc.md` first; it holds the rules for any Slurm cluster. This file holds only what is
true of Explorer, and governs where it and `AGENTS_hpc.md`, `AGENTS_gpu.md` or `AGENTS_general.md`
disagree.

## Cluster facts

| | |
|---|---|
| Cluster | NEU Explorer, Rocky Linux 9.7, Slurm 23.11.6 |
| Login node | `explorer-01` — **no GPU**. Never run computation here. Heavy imports (torch, jax) are killed with exit 137. |
| GPU partitions | `gpu` (8 h), `gpu-short` (2 h), `gpu-interactive` (2 h), `courses-gpu` (24 h) |
| Default partition | `short` — **CPU only**. Always pass `--partition` explicitly. |
| Storage | `/home` and `/scratch`. **There is no `/work`.** |

## Constraints that cause silent failures

**GPU type.** A plain `--gres=gpu:1` may land on a V100 or T4 — compute capability 7.0/7.5, which may be insufficient for your purpose (no
bfloat16, no Flash-Attention kernels). Request `--gres=gpu:a100:1` or `--gres=gpu:h200:1` if you need A100 or H200, respectively.
Request them only if you really need them; other GPUs are easier to get. The full order to ask in is `gpu:h200:1`, then `gpu:a100:1`, then `gpu:v100-sxm2:1`. The last is
fp32 only; if you run on it, say so in every number you report.

**An over-quota GPU request does not fail.** `sbatch` returns success and a job ID, then the job
pends on `QOSMaxGRESPerJob` indefinitely. "Submitted OK" is not a success signal: poll the pending
reason.

**Quota.** Filesystem free space is not your quota. Check the real limit before downloading, and
redirect caches off `/home`:

```bash
export HF_HOME=/scratch/$USER/hf
export PIP_CACHE_DIR=/scratch/$USER/pip
export TORCH_HOME=/scratch/$USER/torch
```

## Strategy for submitting jobs

The partition `courses-gpu` usually has no queue, 24 hour run limit, but GPUs are less powerful there.

## Environment

Compute nodes have outbound internet (PyPI, Hugging Face, GitHub all reachable), so a missing package
can be installed inside a job — but prefer baking it into the image, and prefer a CPU-only job for
any install or verification step, which costs zero GPU-hours.
