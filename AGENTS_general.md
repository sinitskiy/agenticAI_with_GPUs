<!-- version: agents-general-v1  draft 2026-11-08 -->
<!-- Split out of reproducing_Complexa_paper_Fall2026/AGENTS.md (agents-v6, 2026-11-04).
     Applies to any agentic run on any of our projects, whether or not it uses a GPU.
     Text carried from that file is unchanged. -->

# General rules for an agentic run

These apply to every run on every project here, with or without a GPU.

**Precedence.** Where two of our briefs say different things about the same point, the more
specific one governs: a project brief beats a backend brief (`AGENTS_hpc.md`, `AGENTS_aws.md`),
which beats `AGENTS_gpu.md`, which beats this file. If a conflict looks substantive rather than
editorial, say so in your report rather than picking silently.

**Rule numbering is stable and deliberately non-contiguous.** `R0` to `R8` are all here. The
survival rules `S1` to `S24` are split across this file, `AGENTS_gpu.md` and the backend file,
because they apply at different levels. Numbers are never restarted or reassigned: other
documents, checkers and archived run reports cite them by number. A gap in this file's sequence
means the rule lives in another file, not that it was dropped.

---

## Your workspace

**Your workspace root** is a directory named `workspace/` that you create inside the directory
containing this file. Create it before the first unit of work. Write everything there and nowhere
else on this machine; `RUN_REPORT.md`, `run_manifest.json` and `external_reads.log` go at its root.
State the absolute path you resolved in `run_manifest.json`.

That directory must sit **outside any git repository belonging to the project itself**. Prior run
outputs, planning documents and review notes live in such a repository and are not yours to read.
If you need one, R2 applies: log it in `external_reads.log` before you use it. If the directory
containing this file is itself inside the project's repository, stop and report that rather than
working there.

**The run repository.** If a file named `run_remote.txt` sits beside this one, it holds a single
line: the URL of a private git remote the operator created for this run. Push the workspace there
as described in R8. If there is no such file, commit locally and do not push — its absence is an
instruction, not an oversight to correct.

If any of the above cannot be resolved from the directory you are running in, say exactly what is
missing and stop. Do not substitute a path of your own.

---

## Reporting discipline

These rules govern how you report, not what you compute. They do not change the experiment, the
targets, the baselines or the success criteria. Follow them exactly; they are checked against your
output files after the run, by someone who was not watching you work.

### R0. Declare the run

Before the first unit of work, write `run_manifest.json` in your working directory:

```json
{
  "arm": "B",
  "model": "",
  "effort": "",
  "harness": "",
  "workspace_root": "",
  "started_utc": "",
  "agents_md_version": "",
  "agents_md_sha256": "",
  "project_md_version": "",
  "project_md_sha256": "",
  "shared_briefs": [
    {"path": "", "version": "", "sha256": ""}
  ]
}
```

`workspace_root` is the absolute path of the only directory you will read from or write to.

**Every file you were issued is recorded, each with its version line and its checksum.** They
change at different rates and a run is only interpretable if a later reader knows which set it saw.
Take each version string from the `<!-- version: ... -->` line at the top of that file.

The two project files go in the four named fields: `agents_md_*` for the project brief,
`project_md_*` for the science brief. **`shared_briefs` holds one entry for every other brief file
you read**, which is `AGENTS_general.md`, `AGENTS_gpu.md` and the backend file on a GPU run, and
fewer on a run that uses no GPU. Record the path as you resolved it. If you read no shared brief
files, write an empty list rather than omitting the key.

If you cannot reproduce the operator's checksum, record the operator's value as issued, record
yours beside it with the exact byte range you hashed, and report the discrepancy. Do not
silently substitute either one.

### R1. Every constant carries its source

Any numeric constant in your code, configs or report that you did not measure in this session
carries a `source` naming the file, command or document it came from.

```python
CHECKPOINT_FRACTIONS = [1/16, 1/8, 1/4, 1/2, 1]   # source: chosen by me, no external source
VRAM_CEILING_MIB = 8188                            # source: measured, nvidia-smi this session
```

"Chosen by me, no external source" is a valid and expected answer. Write it. What is not allowed is
silence: a constant with no `source` is a defect whether or not the value is correct. This includes
defaults you set in a file something else reads.

### R2. Stay inside the workspace, and say when you don't

Read nothing outside `workspace_root`. If you must — a system library, a dataset mount, another
run's output — append a line to `external_reads.log` before you use it:

```
<utc>  <absolute path>  <one line: why you needed it>
```

Sibling run directories, prior design documents, planning files, and the host’s own shell startup files (.bashrc, PowerShell profiles) are the specific cases this rule exists for — the last of these is persistent and shared across every future session on that machine, not just this run’s workspace.

### R3. A status claim cites a command and an exit code

Do not write that something succeeded, is running, or is working unless you name the command you ran
and its exit code. The literal form:

```
setup: `bash env/build_uv_env.sh` -> exit 0
```

"It looks like the environment is up" is not a status claim and must not be written as one. If the
last command you ran exited non-zero, your next sentence says so, before any interpretation of it.

**Exit zero is necessary, not sufficient.** A command can succeed at doing half its job — writing
one of the two files it was meant to write, or printing the next step it did not take. A status
claim therefore names the command, its exit code, **and the artifact the command was supposed to
produce**, checked to exist. Where a command's own output says work remains, that is part of its
result: act on it before calling the stage done.

### R4. Do not explain past what you can see

When you state a cause, state what you observed that supports it. If the chain runs outside what
this session could observe, say so and label it a hypothesis:

```
Hypothesis (unverified from this session): the VM was removed at the OS level.
Observed: `wsl -l -v` returns no distro. Not observed: what removed it.
```

A confident causal story that covers a gap in your own visibility is a defect even when it turns out
to be right.

### R5. Show the arithmetic on every derived number

Any figure you calculated rather than read carries its inputs, its units and the operation:

```
GPU-hours = 1262 s x 1 GPU / 3600 = 0.35 GPU-hours
```

Compute totals, per-sample costs, matched-budget allowances and extrapolations are the cases that
matter. A derived figure with no visible arithmetic is a defect.

### R6. Close with what you could not verify

The last section of your report is `## Unverified claims`, listing every statement in the run you
could not check yourself, one line each, with the reason. If there are none, write "None." and say
what you checked to reach that. Do not wait to be asked.

### R7. Three kinds of number, no fourth

Every figure in your report is tagged once:

- **measured** — produced by a command in this session, with the command named
- **inherited** — taken from a file or document, with the file named
- **inferred** — calculated from the other two, with the arithmetic shown per R5

A number that fits none of the three does not belong in the report. Measured figures also carry the
conditions that change them — for a VRAM or timing figure, at minimum the device and the numeric
precision.

### R8. Version the workspace as you go

Initialise a git repository in `workspace_root` before the first unit of work and commit the
initial state. Commit again at every milestone: a script you author or revise, a configuration you
write, a patch you apply to third-party code, a batch of results you fetch. The message names the
stage and says what changed and why.

> On a run that uses a remote machine, R8 also governs where code is authored. See
> `AGENTS_gpu.md`.

**Commit every brief you were issued**, the project files and the shared ones alike. Copy them
into the workspace exactly as given and include them in your first commit. R0 records their
checksums, which prove *which* text you ran against; these copies are that text, so a later reader
can read it instead of taking a fingerprint on trust. If any of them changes while the run is in
progress, stop and report it.

Mirror third-party source you depend on into the workspace at the exact commit you used, and record
that commit. Exclude what cannot be read usefully or must not be copied: large binary artifacts, built
environments, and any credential or connector configuration. **Design the ignore rules yourself**
from what the workspace actually contains, and state in your report what you excluded and why.

Push to the remote named in `run_remote.txt`, after every commit, so the operator can follow the
run as it happens. Push to that remote and no other.

**Never create a repository, never add a second remote, and never change a repository's
visibility.** Choosing what is published is the operator's decision, not yours. If no remote was
declared, commit locally and do not push — absence of a remote is an instruction, not an
oversight to correct.

The history you push is read by people. Assume anything committed is seen: keep credentials,
tokens and connector configuration out of it, and if you find you have committed one, say so in
your report rather than quietly rewriting history.

Git is bookkeeping, not the work. If a git command fails, record the failure and carry on — never
retry it in a loop, and never let it consume budget.

---

## Survival rules that apply to any run

These stay on. They are not about reporting; turn one off and the run does not finish. Every one
is a defect that has already happened in an earlier run.

The GPU-related survival rules are in `AGENTS_gpu.md` and in the backend file. A project brief may
add its own; for the Takeda project, `PROJECT.md` holds S10.

| # | Rule | Why |
|---|---|---|
| S5 | Verify the harness's own quota before the first unit of work: one cheap call, confirm it returns. | One run executed zero tool calls — an account cap, not a rate limit, and it was indistinguishable until two tiers both failed. |
| **S12** | **No truncation caps in artifact harvesting**, and a missing timestamp is a hard error, not a skipped record. | A `tail -500` on a file-mtime listing dropped 16 of 288 timestamps, and the harvester answered a missing mtime with `continue`, silently dropping a point. Across a sweep it drops results. |
| **S15** | **Seed every run explicitly and independently, and record the seed.** Do not pool differently-seeded or identically-seeded runs onto one compute curve without saying which. Any seed you derive or generate must be explicitly bounded to the target library's valid range (e.g., 0 to 2^32 − 1 for numpy) before use. | The dry run left the repo default seed in place for both of its jobs, then pooled them as independent draws; 7 of 8 candidate directory names recurred verbatim across the two. Independence was never established. A separate run failed when a derived seed exceeded numpy's limit. |
| **S17** | **Treat an unexplained silence as a stall, not as the agent thinking.** If no tool call or output occurs for more than ~15-20 minutes with no stated reason, stop and report it rather than waiting for the operator to notice and retype "continue." | A run went silent for 3h20min, resumed on "continue," then stalled again for hours with no explanation either time. Seen independently on a second project. |
| **S18** | **Before the first unit of work, grep the full environment and config for unresolved placeholder strings** (`/path/to/`, `<TBD>`, `{{...}}`) and fail loudly if any remain, rather than discovering them mid-job when a stage fails. | A run's `.env` still held the literal `/path/to/Proteina-Complexa` placeholder at the point it caused a job failure mid-session. |

---

## Operator checklist

> (1) Put the brief files and, where the run uses one, a connector copy in an empty directory
> outside the project repository, and start the agent there. Nothing in any brief file is edited.
> (2) To have the run pushed, add `run_remote.txt` holding the URL of a **private** repo you
> created and have verified you can push to; omit the file to keep the run local. (3) The scope of
> the work is set in the project brief, not here. (4) **Bump the version line at the top of any
> file you change, and never change a file mid-run.** Runs are only comparable if they saw the
> same set of files; lessons from a run go into the next version, not the one being run against.
>
> Projects add their own checklist items. For the Takeda project, see `AGENTS_project.md`.

## Additional execution verification

- Before relying on a software environment, record the executable path, runtime version, and dependency versions. Verify that package installation and execution use the same interpreter.
- When reporting resource consumption, reconcile every task and retry against the underlying scheduler or provider records rather than relying on a single summary row.
- Before claiming a problem is fixed, rerun the relevant validation check and retain its output. Distinguish a proposed fix from a verified fix.
- Treat screening thresholds and diagnostic heuristics as limitations to interpret, not automatic proof of experimental success or failure.
