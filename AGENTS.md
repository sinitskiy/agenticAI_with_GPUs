# Agent guide — agenticAI_with_GPUs

Read by Codex and other agents that honour `AGENTS.md`. `GEMINI.md` points here, and Claude Code
auto-discovers the skills below, so there is one copy of everything.

## The brief files in this repository

Four of the five parts of a run brief live here, because they apply to more than one project. The
fifth is project-specific and lives in the project's own repository.

| File | Covers |
|---|---|
| `AGENTS_general.md` | Workspace, reporting rules R0 to R8, survival rules that apply to any run |
| `AGENTS_gpu.md` | The connector, and survival rules for work sent to an external GPU |
| `AGENTS_hpc.md` | The Explorer cluster and Slurm |
| `AGENTS_aws.md` | AWS, currently a placeholder |

**These four are the single source of truth for how a run is conducted.** Nothing in this guide,
in `GEMINI.md`, in the skills or in `README.md` restates them; where one of those files needs a
rule, it links here. If you find the same rule written twice with different wording, that is a
defect: report it rather than choosing.

## Reusable procedures live in `.claude/skills/`

Despite the directory name, these are **not Claude-specific**. Each is a directory containing a
`SKILL.md`: plain markdown, with a short YAML header naming the procedure and saying when to use
it. The header exists so Claude Code can auto-discover the file; if your tool does not use it,
ignore it and read the body.

**List that directory and read whichever matches your task.** Skills are added over time, so the
directory is the index — this file deliberately does not enumerate them.

```bash
ls .claude/skills/*/SKILL.md
head -5 .claude/skills/*/SKILL.md   # the headers say what each one is for
```

Some skills ship helper scripts alongside their `SKILL.md`. Those read state and report; anything
that changes state stays in your own commands, so it lands in `audit.log`.

Skills in this repo are **scaffolding**, and each says so in its own header. If you use one, state
in your report that the step was assisted — otherwise a reader comparing against unassisted runs
will attribute the difference to the model rather than to the help.

Read the `gpu-env-build` skill before you install anything.

## What else is here

| Path | |
|---|---|
| `compute/connector.py` | CLI to reach a GPU: submit a job, poll it, read its logs, pull artifacts back, cancel it |
| `compute/RUNBOOK_hpc.md` | Explorer: SSH keys, first job, monitoring, troubleshooting |
| `compute/RUNBOOK_runpod.md` | RunPod setup and usage |
| `compute/SMOKE_TEST_PROMPT.md` | Verify a backend end to end before trusting it |

### Recording what a run produced

A run that does not record its own work cannot be put on a cost axis afterwards, and no amount of
reading the artifacts later recovers it. These eight files are that recording layer. **One of them
you call; the other seven read what you produced.**

| Path | |
|---|---|
| `compute/emit.py` | **The one you call.** `import emit`, then `stage()`, `design()`, `score()`, `cluster()`, `job_cost()`, `run_ended()`, `curve()`. Validates every record at write time and raises rather than guessing |
| `compute/validate.py` | Conformance levels 0–3 on an event directory. Costs nothing, so run it at submit, before a GPU is allocated |
| `compute/record.py` | Builds one run record from a run directory. Every field nullable: a missing source is `null`, never zero |
| `compute/mlflow_load.py` | Loads run records into MLflow. Store and experiment name come from `MLFLOW_TRACKING_URI`, `MLFLOW_ARTIFACT_ROOT`, `MLFLOW_EXPERIMENT_NAME` |
| `compute/fetch_events.py` | Pulls a run's event files back off the cluster |
| `compute/watch.py` | Tails a run's events while it is still going |
| `compute/emit_smoke.sbatch` | End-to-end self-test of the recording path on a node |
| `compute/emit_drip.sbatch` | Writes records slowly, to check a long run keeps recording |

**Engine here, policy in the project.** `emit.py` ships the run/stage/job lifecycle, the writer and
the validator. It does **not** ship metrics, success thresholds, or the records describing what a
run produced — those differ per project, and one project's science stored here would read as a
general fact. They come from the project's own `rules.json`, loaded at import from `$EMIT_PROFILE`
or found from `RUN_DIR` upward, declaring:

| key | |
|---|---|
| `metrics` | the quantities scored, with units in the names |
| `enums` | field → allowed values, checked wherever that field appears |
| `kinds` | the domain records — for a protein-binder project, `design`, `score`, `cluster` |
| `rules` | the scoring rules, each with its criteria and the brief line it came from |

`run_started` reports `rules_sha256` and `profile`, injected by the writer rather than asked for,
so a reader can always tell which thresholds produced the numbers that follow. `brief_sha256`
covers the prose brief and not that file.

With no profile the engine still records a lifecycle, which is what a smoke test on a bare node
needs, and `score()` raises rather than inventing a threshold nobody chose.

**Three things worth knowing before you use it.** Identifiers come from the environment, never from
you: `emit` reads `SLURM_JOB_ID` itself, so the link from an artifact to the allocation that paid
for it cannot be forgotten. Records go to `RUN_DIR/events/<job>-<pid>.jsonl`, one file per writing
process, because an append from two processes to one file on a cluster filesystem is not atomic —
the failure would be interleaved half-lines, which is worse than a missing file because it looks
like data. And the file is append-only and flushed on write, so a walltime kill costs only the
lines never flushed; a file assembled at the end is lost entirely.

Your job script sets `RUN_ID`, `RUN_DIR` and `RUN_STAGE`. `connector.py submit` exports only
`HPC_PROJECT_DIR` and the cache paths, so a script that omits them fails at the first record.
