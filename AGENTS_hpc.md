<!-- version: agents-hpc-v2  draft 2026-11-14 -->
<!-- Manually edited by AVS. Specific to the Explorer HPC cluster at Northeastern University. Not relevant to AWS or RunPod. -->

# GPU execution on the Explorer HPC cluster

Read `AGENTS_general.md` and `AGENTS_gpu.md` first. This file holds only what is true of Explorer
and of Slurm, and governs where it and those two disagree.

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

**Walltime is a hard kill.** Slurm terminates at the limit with no grace period. Anything longer
than the partition limit must checkpoint to disk and be restartable from that checkpoint.

**Quota.** Filesystem free space is not your quota. Check the real limit before downloading, and
redirect caches off `/home`:

```bash
export HF_HOME=/scratch/$USER/hf
export PIP_CACHE_DIR=/scratch/$USER/pip
export TORCH_HOME=/scratch/$USER/torch
```

**Line endings.** A Windows-authored script reaches the cluster with CRLF and `sbatch` rejects it.
`connector.py submit` strips this; by hand, use `tr -d '\r'`.

**Output buffering.** Slurm's output file is block-buffered; without `PYTHONUNBUFFERED=1` a `tail`
of a running job shows nothing.

## Strategy for submitting jobs

Depending on the current state of the queue, it may be more efficient to requests longer or shorter allocations. Make this decision explicitly.

Asking for shorter allocations may give you higher priority on the queue or even switch to another partition (e.g., `gpu-short` instead of `gpu`).
On the other hand, this may result in wasting time on pending ("PD") jobs before they start.

Asking for longer allocations and running several tasks on them may work better in order not to spend time on pending jobs.

The cheaper the GPU type, the easier it is to get it. The partition `courses-gpu` usually has no queue, 24 hour run limit, but GPUs are less powerful there.

## Environment

Software may run inside an Apptainer image rather than a conda environment on the host:

```bash
apptainer exec --nv /path/to/image.sif python your_script.py
```

`--nv` exposes the GPU. Without it the container sees no device.

Compute nodes have outbound internet (PyPI, Hugging Face, GitHub all reachable), so a missing package
can be installed inside a job — but prefer baking it into the image, and prefer a CPU-only job for
any install or verification step, which costs zero GPU-hours.

## Job scripts

Every job script should:

- carry `#SBATCH` directives before the first command;
- write a `PROGRESS` line per unit of work, so a tail shows advancement;
- on a job that requests a GPU, sample telemetry to CSV alongside a heartbeat, so a stalled job is
  distinguishable from a CPU-bound one (both read 0% GPU). **Capture the sampler's own stderr**
  into the log rather than discarding it: a sampler that silently writes an empty file leaves no
  way to find out why;
- where a sampler runs, clean it up with `trap cleanup EXIT TERM INT` — and kill the sampler's
  **children** (`pkill -P "$p"`) before the sampler itself, or orphaned `sleep`/`nvidia-smi`
  processes keep the job cgroup alive and Slurm bills you for minutes after your last line of work.
  This has cost real GPU-hours on this cluster.

`telemetry_demo.sbatch` is the reference skeleton and has the orphaned-child bug; fix it rather than
copying it.

## State lives on disk, not in the conversation

A job may queue longer than your session lasts. Write every job ID to a file at submission. Any
later session recovers full status from `sacct -j <id>` alone — provided you saved its output. Never hold a job ID only in conversation context.

### Recording, on Slurm

The recording rules are in `AGENTS_general.md`. Two details are Slurm's.

`emit` reads **`SLURM_JOB_ID`** from the environment itself, so a record is attributed to the job
that wrote it without you passing an id.

`job_cost()` takes its figures from **`sacct`**, and a job's own `sacct` figures are not final while
it runs. So record a job's cost *after* it ends — from a later job's `admin` stage, or from a short
CPU-only job, which costs no GPU-hours. **Do this for every job, including failed ones and ones
cancelled while pending:** a failed allocation is charged in full, and a cost curve that omits it is
retrospectively optimistic.

```
sacct -j <id> -X -P -n -o JobID,State,ElapsedRaw,Start,End,Partition,NodeList
```

Slurm writes states with spaces in them, such as `CANCELLED by 104766`. A reader that splits the
state field on whitespace drops every cancelled job silently, which hides exactly the category worth
accounting for.

---

## Survival rule specific to Slurm

The other survival rules are in `AGENTS_general.md` and `AGENTS_gpu.md`.

| Rule | Why |
|---|---|
| Author job scripts with LF endings, or strip CR before submitting. | A Windows-authored script reaches the cluster with CRLF and `sbatch` rejects it. `connector.py submit` strips it; by hand it does not get stripped. |
| When picking a job's log to read as current, distinguish "still running, has not printed its summary yet" from "finished without ever printing one." Do not fall back to "the last log with records," since a live job with no summary yet is not the same as a dead one. | A dry run's monitoring logic picked a dead job's log instead of a live job's on four cells, because the live job had not yet printed its CELL SUMMARY line. Had the live job died before summarizing, its entire output would have been silently lost. |
| A cancelled job still holds the GPU for Slurm's kill grace period (observed as a fixed ~601s gap on this cluster), during which real work can still land. Charge a cancelled job for the full duration it held the GPU, not only the duration Slurm's own accounting billed. | Two cancelled jobs each showed an identical 601s unbilled gap; one of them had banked real output (a completed round) inside that gap, which a naive ledger reading Slurm's billed time alone would have missed entirely. |

## Additional SLURM and HPC safeguards

- Verify the effective time limit, GPU allocation, and other scheduler resources after submitting each job. Command-line options may override directives embedded in a batch script.
- When calculating GPU-hours, aggregate every relevant SLURM array-task allocation, including failed, timed-out, and cancelled tasks. Avoid double-counting `.batch` and `.extern` accounting steps.
- Before restarting a cancelled or timed-out simulation, confirm that the earlier job has fully terminated and that the checkpoint matches the current topology, atom count, and simulation configuration.
- Validate command arguments and file paths across local and remote shells. On Windows Git Bash, prevent unintended MSYS path conversion when passing Linux paths to remote commands.
- Keep scheduler accounting output and job logs so resource usage, failures, and fixes can be independently checked.
- Before reporting final GPU-hours, reconcile the ledger against the complete SLURM job-status records by job ID. Flag every completed or GPU-allocated job missing from the ledger, calculate its GPU-hours separately, and report both the original and corrected totals.
