# Agent guide — agenticAI_with_GPUs

Read by Codex and other agents that honour `AGENTS.md`. `GEMINI.md` points here, and Claude Code
auto-discovers the skills below, so there is one copy of everything.

## The brief files in this repository

Five of the parts of a run brief live here, because they apply to more than one project. The
project-specific part lives in the project's own repository.

| File | Covers |
|---|---|
| `AGENTS_general.md` | Workspace, reporting rules R0 to R8, survival rules that apply to any run |
| `AGENTS_gpu.md` | The connector, and survival rules for work sent to an external GPU |
| `AGENTS_hpc.md` | Slurm clusters in general |
| `AGENTS_explorer.md` | The Explorer cluster: its partitions, GPU types, storage and quota |
| `AGENTS_aws.md` | AWS, currently a placeholder |

**These five are the single source of truth for how a run is conducted.** Nothing in this guide,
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
