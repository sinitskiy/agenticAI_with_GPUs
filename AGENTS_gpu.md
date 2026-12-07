<!-- version: agents-gpu-v3  draft 2026-12-07 -->
<!-- Manually edited by AVS. Applies to any run that sends work to an external GPU, whichever backend.
     Not relevant to projects that use no GPU. -->

# Running computations on an external GPU

Read `AGENTS_general.md` first; it holds the workspace, reporting and non-GPU survival rules.
This file covers reaching a GPU that is not on the machine you are running on, whether that is
the HPC cluster, AWS or RunPod. The backend file for the machine you were given
(`AGENTS_hpc.md`, `AGENTS_aws.md`) holds the facts specific to it and governs where the two
disagree.

---

## The connector

**Every path in this file is relative to the connector directory**, the one holding this file. The
project brief says where that directory sits in your run folder and what it is called; do not
assume a name.

Determine the connector's provenance yourself rather than expecting it written here —
`git -C <dir> remote get-url origin` and `git -C <dir> rev-parse HEAD` — and record both, with
their exit codes, in `run_manifest.json`.

Work from a copy of the connector whose `audit.log` and `jobs.jsonl` are empty, so they hold your
actions and no earlier run's. 
If these two files are not empty, move them to `audit${N}.log` and `jobs${N}.jsonl`, where N 
is the smallest integer such that these two files don't exist yet, and after that create empty `audit.log` and `jobs.jsonl`.
The file `connector_config.json` is not in the repository and carries the
operator's cluster identity: **use it as given and do not read it for any purpose other than
running the CLI.** If it is absent, copy `connector_config.example.json`, report that `user` and
`account` are missing, and stop rather than guessing them.

`.claude/skills/` holds reusable procedures; read `gpu-env-build` before installing anything.

---

## Where you run

You run on the operator's laptop, not on the cluster. The cluster is a batch backend you reach over
SSH. Work is submitted to a scheduler and runs later, without you attached.

`compute/connector.py` is the interface. Configuration lives in `compute/connector_config.json`.

```bash
python connector.py check                      # config + connectivity
python connector.py preflight                  # survey the login node
python connector.py submit <script.sbatch>     # stage + sbatch, records the job id
python connector.py status                     # queue + today's history
python connector.py watch <jobid>              # poll until it leaves the queue
python connector.py logs <jobid>               # job stdout
python connector.py fetch <jobid>              # pull logs + telemetry locally
python connector.py ledger                     # GPU-hours, cumulative, completion order
```

## You drive the full loop

You have two-way access: read and write files on the cluster, submit jobs, poll them, read their
output, edit the code, resubmit. Iterate until the work is done.

```
write/edit script → submit → poll → read logs → diagnose → fix → resubmit
```

Every action is appended to `compute/audit.log` so the operator can see what you did and when. Do
not suppress or edit that file.

**If the operator asks for the three-step split instead** — you prepare inputs, they submit, you
process results — then stop after preparing and report the exact command for them to run. Default is
the full loop.

## Sharing one GPU between frameworks

**JAX and torch sharing one GPU.** Set `XLA_PYTHON_CLIENT_PREALLOCATE=false`, or JAX's default
pre-allocation starves torch.

## Compute accounting

**Keep the hardware attestation beside the results, not in chat.** A figure that cannot be tied to the environment that produced it is
not reproducible, so the attestation file goes into the run folder with the results it explains.

**If a ceiling on the total number of allocated GPU-hours is set.** The GPU-hours of allocated GPU time include environment setup inside the
allocation and all failed attempts. Checkpoint and parameter downloads staged outside the allocation
do not count against it. Stop at the ceiling and report where you got to. Do not request an
extension inside the run. Cancelled jobs, failed smokes and retries are charged in full.
Before the first GPU job, write a plan allocating the ceiling across all
methods and targets. Update the plan as you run GPU jobs. A method or target that cannot be given a
fair share of the budget must be reported as under-resourced.


## Where code is authored

Author code on this machine and transfer it. **Do not create or edit code directly on the remote
machine.** Where you must change third-party source in place, save the diff into the workspace and
commit it. Compute storage is scratch space and is purged; a patch that exists only there is a
change nobody can audit and you cannot reproduce.

---

## Survival rules for GPU work

Same standing as the survival rules in `AGENTS_general.md`. These are the
ones that are only relevant when work is sent to a GPU.

| Rule | Why |
|---|---|
| Before downloading large artifacts, establish the real quota on **every** volume the runtime touches, including ones your project directory does not live on — **or record evidence that no limit is readable**, naming each tool tried with its return code, and say what you measured instead. | A WSL2 virtual disk filled `C:` to 105 MB free during a 6.7 GB checkpoint download, crashing the VM, although the project was correctly on `D:`. |
| Attest the hardware before planning around it: GPU present, vendor, VRAM, compute capability, CUDA runtime. Report all five. Stop if any is absent. | Two runs spent their effort before an Apple-Silicon/CUDA mismatch became decisive. An Apple Silicon GPU is not a CUDA GPU. |
| Request the GPU **model**, never a bare `--gres=gpu:1`. | A bare request can land on a V100 or T4: no bf16, no Flash-Attention. The job then fails deep inside a running job, after queueing, not at submit. |
| Measure VRAM on the smallest unit of work before committing to the largest, and record the numeric precision you measured at. | Same card class, 2.6× apart on speed and memory, purely from float32 vs bf16. A VRAM figure without its precision is not a measurement. |
| Make long work resumable from disk, and stage large downloads outside the GPU job. | Slurm kills at the walltime limit with no grace period. A 6.7 GB download inside a GPU job spends GPU time on bandwidth. |
| Compute the GPU-hour ledger from recorded timestamps, not by hand, and report it as a running total in completion order. | A 60× unit error ("21 min = 21 GPU-hours") survived into the group's planning numbers. Completion order matters separately: score order implies foreknowledge. |
| Write every job ID to disk at submission, before anything else. Recover state from the scheduler, never from conversation context. | A job may queue longer than the session lasts. A `submit` that returns non-zero may still have created a job — the dry run lost a GPU job this way and only found it in `squeue`. Re-check by job name before retrying. |
| Save the scheduler's output, not just its exit code. `sacct` state, elapsed, Start and End go into the run folder as files. | The dry run's `audit.log` recorded every `sacct` command and `rc=0` but discarded stdout, and `jobs.jsonl` carried no state or elapsed fields. Every elapsed time in its ledger was unauditable from disk. |
| Check return codes between pipeline stages. No unconditional `exit 0`. | `set -uo pipefail` without `set -e` and no inter-stage checks means a timed-out generation is followed by filter/evaluate/analyze over partial samples, and the job reports success to Slurm. |
| Harvest artifacts by run identity, not by mtime window. | `-newermt "-6 hours"` pulled three earlier runs' result CSVs into one job's log, and the parser printed a success table for every block it found with no run filter — a double-count trap for anyone summing logs. |
| The remote machine is shared and persistent. Work under a run-unique root you create, and do not reuse or extend another run's. If you find prior state where you intended to work, report it, say whether you used it, and disclose anything you changed there. | Compute storage outlives runs. A path chosen independently held 21.6 GB of an earlier run of the same project, including its results directory — which a harvester would have counted as this run's. Reusing a prebuilt environment also makes a cost curve omit setup it never paid for.
| Submitting through the connector's `--export=ALL` exports the login node's own environment to the job, which can silently override variables you intended the job to use. Bake per-job parameters into the generated script itself rather than relying on environment export. | A dry run caught this before any GPU time was spent: `CELL_*` variables would never have reached `sbatch`, since the login node's environment took precedence. |
| Validate every path and variable a job's stages will need in one CPU-only job before the first GPU submission for that job type. Do not discover missing config one variable at a time by resubmitting to GPU after each fix. | Three separate GPU jobs were spent finding three instances of the same underlying fault (three different missing paths), each found only after the previous one's fix was resubmitted to GPU. |
| A plain `timeout` is not a stop. It sends SIGTERM, which a process can catch and only log: some frameworks, PyTorch Lightning among them, do not exit on it. Use `timeout -k <grace> <limit> <command>` so SIGKILL follows if the process is still running. | A generation stage under `timeout 300` logged `Received SIGTERM: 15` and kept running for 93 s more, on a GPU the job was still paying for. |
| Judge a stage by the artifacts it was meant to produce, not by its exit code alone, and record the exit code beside the verdict. Check that the expected outputs exist and are complete (the expected number of files or rows). A non-zero code, such as the 124 from `timeout`, can arrive after the work is finished, and acting on it alone discards that work. So stop when the outputs are missing or partial. | A generation stage wrote all its outputs and then exited 124 at its timeout. The script took 124 for failure and skipped the evaluation stages, so the 0.4 GPU-hour job produced no recorded results. |
| Before advanced installations on a remote machine, check for availability there via `module load` | A run spent an hour on installing another CUDA version on an HPC cluster, while the required version could have been loaded in a few seconds by `module load cuda/{version_number}` | 

## Additional GPU environment and runtime checks

- Before installing GPU packages, verify the active Python interpreter and package destination. Use the intended environment's explicit Python path when activation is unreliable, and prevent incompatible user-site packages from taking precedence.
- **Do not reinstall what the environment already has.** Before installing anything, list what is
  already present, using the interpreter the job will use:

  ```bash
  "$PY" -m pip list --format=freeze          # uv: uv pip freeze --python "$PY"
  ```

  Run this where it costs no GPU time (on Slurm, a CPU-only job, not the login node). Whatever is
  already installed and satisfies what the repo declares is used as it stands: do not install,
  upgrade or reinstall it, and say in your report what you found and reused. This applies to every
  package, not only the large frameworks; for system software such as CUDA and compilers, the
  `module load` rule above applies instead.

  When you install what is genuinely missing, constrain the installer to the versions already
  present so it cannot replace them:

  ```bash
  "$PY" -m pip list --format=freeze > constraints.txt
  "$PY" -m pip install -c constraints.txt -r requirements.txt   # or -e ., whichever the repo uses
  ```

  With uv, `uv pip freeze` and `uv pip install --constraint` are the equivalents. A constraints
  file takes only `name==version` lines, so drop anything else the freeze emits, such as editable
  entries.

  If the resolver then reports a conflict, something already installed genuinely does not fit what
  the repo needs. Report which package and which two versions, and decide explicitly; do not drop
  the constraint and let the resolver pick a new build. This does not override a repo's own
  installer that builds a fresh environment with its own pins.
- Verify the GPU driver, CUDA runtime, and framework build are compatible before launching expensive jobs. Run a small GPU smoke test first.
- Before starting a long training run, record the acceptance criteria, checkpoint strategy, and stopping conditions. Report whether the trained model passed the specified gate rather than judging success by epoch count alone.
- Record GPU allocation time for successful, failed, and retried jobs; do not omit setup time run on a GPU node or unsuccessful attempts.

## Additional instructions for scientific computations commonly run on GPUs

### Molecular dynamics (MD) simulations and their analysis
- Validate candidate structures for severe atomic clashes before MD simulations, and follow the best practices of preparing a system for a simulation.
- Near a file with an MD trajectory, always write the topology and other files for the simulated system required to load the MD trajectory.
- Before structural analysis, verify chain identities and select interacting chains using spatial contacts rather than chain order alone. Complexes with no interface contacts are evidently incorrect.
- Check that trajectory topology and atom counts match before analysis.
- Correctly reconstruct molecules across periodic boundaries before computing RMSD or interface contacts, such that you don’t run computations for a more distant PBC copy of the relevant molecule and don’t artificially split a molecule into two parts across the PBC border.

### Folding biomolecules 
- When you run AlphaFold-type solfware (including Boltz, Chai, and similar), keep the generated 3D geometries.
