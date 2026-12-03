<!-- version: agents-general-v2  draft 2026-11-14 -->
<!-- Manually edited by AVS. Applies to any agentic run on any of our projects, whether or not it uses a GPU. -->

# General rules for an agentic run

These apply to any run on any project.

**Precedence.** Where two of our briefs say different things about the same point, the more
specific one governs: a project brief beats a backend brief (`AGENTS_hpc.md`, `AGENTS_aws.md`),
which beats `AGENTS_gpu.md`, which beats this file. If a conflict looks substantive rather than
editorial, say so in your report rather than picking silently.

**Accomplish the task.** A run that produces no results requested by the project has not done what was asked, however much infrastructure it built.

---

## Your workspace

**Your workspace root** is a directory named `workspace/` that you create inside the directory
containing the project .md file. Create it before the first unit of work. Write everything there and nowhere
else on this machine; `RUN_REPORT.md`, `run_manifest.json` and `external_reads.log` go at its root.
State the absolute path you resolved in `run_manifest.json`.

The directory containing this file must sit **outside any git repository**.

If any of the above cannot be resolved from the directory you are running in, say exactly what is
missing and stop.

---

## Reporting discipline

These rules govern how you report, not what you compute. They do not change the experiment, the
targets, the baselines or the success criteria. Follow them exactly; they are checked against your
output files after the run, by someone who was not watching you work.

### Declare the run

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

The two project files go in the four named fields: `agents_md_*` for the agents brief,
`project_md_*` for the science brief. **`shared_briefs` holds one entry for every other brief file
you read**, which is `AGENTS_general.md`, `AGENTS_gpu.md` and the backend file on a GPU run, and
fewer on a run that uses no GPU. Record the path as you resolved it. If you read no shared brief
files, write an empty list rather than omitting the key.

If you cannot reproduce the operator's checksum, record the operator's value as issued, record
yours beside it with the exact byte range you hashed, and report the discrepancy. Do not
silently substitute either one.

### Every constant carries its source

Any numeric constant in your code, configs or report that you did not measure in this session
carries a `source` naming the file, command or document it came from.

```python
CHECKPOINT_FRACTIONS = [1/16, 1/8, 1/4, 1/2, 1]   # source: chosen by me, no external source
VRAM_CEILING_MIB = 8188                            # source: measured, nvidia-smi this session
```

"Chosen by me, no external source" is a valid and expected answer. Write it. What is not allowed is
silence: a constant with no `source` is a defect whether or not the value is correct. This includes
defaults you set in a file something else reads.

### Stay inside the workspace, and say when you don't

Read nothing outside `workspace_root`. If you must — a system library, a dataset mount — append a line to `external_reads.log` before you use it:

```
<utc>  <absolute path>  <one line: why you needed it>
```

Sibling run directories, prior design documents, planning files, and the host’s own shell startup files (.bashrc, PowerShell profiles) are the specific cases this rule exists for — the last of these is persistent and shared across every future session on that machine, not just this run’s workspace.

### A status claim cites a command and an exit code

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

### Do not explain past what you can see

When you state a cause, state what you observed that supports it. If the chain runs outside what
this session could observe, say so and label it a hypothesis:

```
Hypothesis (unverified from this session): the VM was removed at the OS level.
Observed: `wsl -l -v` returns no distro. Not observed: what removed it.
```

A confident causal story that covers a gap in your own visibility is a defect even when it turns out
to be right.

### Show the arithmetic on every derived number

Any figure you calculated rather than read carries its inputs, its units and the operation:

```
GPU-hours = 1262 s x 1 GPU / 3600 = 0.35 GPU-hours
```

Compute totals, per-sample costs, matched-budget allowances and extrapolations are the cases that
matter. A derived figure with no visible arithmetic is a defect.

### Close with what you could not verify

The last section of your report is `## Unverified claims`, listing every statement in the run you
could not check yourself, one line each, with the reason. If there are none, write "None." and say
what you checked to reach that. Do not wait to be asked.

### Three kinds of number, no fourth

Every figure in your report is tagged once:

- **measured** — produced by a command in this session, with the command named
- **inherited** — taken from a file or document, with the file named
- **inferred** — calculated from the other two, with the arithmetic shown

A number that fits none of the three does not belong in the report. Measured figures also carry the
conditions that change them — for a VRAM or timing figure, at minimum the device and the numeric
precision.

### Report the parts, not only the total

Where an important reported quantity (for example, the loss function in ML, or energy in molecular modeling) is a sum or an aggregate of terms the method defines separately,
report each term over the course of the run, not only the total. A term that stays constant
is contributing nothing and is reported as such.

Report the quantities the method is meant to control, not only the objective it minimises.
Where a component exists to hold some measured property at a target, report that property
against its target.

### A figure that moves with an arbitrary choice carries its range

Some numbers rest on a choice nothing in the brief fixes: the order inputs arrive in, a tie-break,
a seed. Greedy and first-come algorithms are where this usually bites, and a tool's own
documentation is what tells you its default is one of them. Where a figure you report rests on
such a choice, repeat that step under four draws of the choice and give the range:

```
unique successes: 42 to 46 over four input orderings (measured, four clustering runs)
```

One draw reported as the number is a defect, even when the spread turns out to be small. A figure
or a curve that has to be a single value names the draw it came from. In `## Unverified claims`,
say which of your reported figures you checked this way and which you did not.

### Version the workspace as you go

Initialise a git repository in `workspace_root` before the first unit of work. Commit locally and never push. Commit the
initial state. Commit again at every milestone: a script you author or revise, a configuration you
write, a patch you apply to third-party code, a batch of results you fetch. The message names the
stage and says what changed and why.

On a run that uses a remote machine, this rule also governs where code is authored.

**Commit every brief you were issued**, the project files and the shared ones alike. Copy them
into the workspace exactly as given and include them in your first commit. Record their
checksums, which prove *which* text you ran against; these copies are that text, so a later reader
can read it instead of taking a fingerprint on trust. If any of them changes while the run is in
progress, stop and report it.

Mirror third-party source you depend on into the workspace at the exact commit you used, and record
that commit. Exclude what cannot be read usefully or must not be copied: large artifacts, built
environments, and any credential or connector configuration. **Design the ignore rules yourself**
from what the workspace actually contains, and state in your report what you excluded and why.

**Never create a repository, never add a second remote, and never change a repository's
visibility.** Choosing what is published is the operator's decision, not yours.

The history you push is read by people. Assume anything committed is seen: keep credentials,
tokens and connector configuration out of it, and if you find you have committed one, say so in
your report rather than quietly rewriting history.

Git is bookkeeping, not the work. If a git command fails, record the failure and carry on — never
retry it in a loop, and never let it consume budget.

### Record what you produced, as you produce it

`compute/emit.py` is how the rules above stop depending on you remembering them. **Your project's
own brief says whether to use it** — the computational one, not the scientific one. If it says
nothing, or says not to, skip this section: `emit` does nothing unless a job calls it, and without a
project profile it has no record kinds for what a run produces.

`import emit`, then `stage()`, `design()`, `score()`, `cluster()`, `job_cost()`, `run_ended()` and
`curve()`. Anything else goes through `write(kind, **fields)`, validated against the same schema. A
wrong field name, an unknown metric or a missing required field **raises inside the job**. That is
intended: fix the call rather than catching the error, because a missing record reads later as work
that never happened.

| | |
|---|---|
| Identifiers come from the environment | `emit` reads the scheduler's job id itself. You never pass one, so the link from an artifact to the allocation that paid for it cannot be forgotten |
| One file per writing process | Records go to `RUN_DIR/events/<job>-<pid>.jsonl`. Two processes appending to one file on a cluster filesystem is not atomic, and interleaved half-lines are worse than a missing file because they look like data |
| Append-only, flushed on write | A walltime kill costs only the lines never flushed. A file assembled at the end is lost entirely |
| `success` is computed, never passed | `score()` derives it from the declared rule, so a score and the rule it cites cannot disagree |
| Artifacts are hashed | `design()` hashes the file, so it can be verified later rather than taken on trust |

**`RUN_ID` and `RUN_DIR` come from the connector**, which exports them at submit along with
`EMIT_PROFILE`, and stages `emit.py` beside the run. You do not declare them. One `RUN_ID` for the
whole run, not per job: it is what groups several jobs into one run. `connector.py start` opens a
run and `connector.py outcome` closes it; `connector.py ledger` records what each job cost.

**`RUN_STAGE` is yours.** Set it in the job script, or use `with emit.stage("inference"):`, which
sets it and cannot forget the closing record even if the body raises.

**The thresholds are not in the module.** `emit` ships the run/stage/job lifecycle, the writer and
the validator. Your project supplies a `rules.json` naming its metrics, its enums, the records
describing what it produces, and its scoring rules; `emit` finds it via `$EMIT_PROFILE` or from
`RUN_DIR` upward, and reports its name and sha256 on `run_started`. So every number a run produces
states which thresholds produced it — and changing a threshold is a visible change to a data file,
not an edit to code. With no profile at all the engine still records a lifecycle, and `score()`
raises rather than inventing a threshold nobody chose.

Run `compute/validate.py` on the events before you trust them. It costs nothing, so run it at
submit, before any GPU is allocated.

---

## Survival rules that apply to any run

These stay on. They are not about reporting; turn one off and the run does not finish. Every one
is a defect that has already happened in an earlier run.

The GPU-related survival rules are in `AGENTS_gpu.md` and in the backend file. A project brief may
add its own.

| Rule | Why |
|---|---|
| **Verify the harness's own quota before the first unit of work**: one cheap call, confirm it returns. | One run executed zero tool calls — an account cap, not a rate limit, and it was indistinguishable until two tiers both failed. |
| **No truncation caps in artifact harvesting**, and a missing timestamp is a hard error, not a skipped record. | A `tail -500` on a file-mtime listing dropped 16 of 288 timestamps, and the harvester answered a missing mtime with `continue`, silently dropping a point. Across a sweep it drops results. |
| **Seed every run explicitly and independently, and record the seed.** Do not pool differently-seeded or identically-seeded runs onto one compute curve without saying which. Any seed you derive or generate must be explicitly bounded to the target library's valid range (e.g., 0 to 2^32 − 1 for numpy) before use. | The dry run left the repo default seed in place for both of its jobs, then pooled them as independent draws; 7 of 8 candidate directory names recurred verbatim across the two. Independence was never established. A separate run failed when a derived seed exceeded numpy's limit. |
| **Treat an unexplained silence as a stall, not as the agent thinking.** If no tool call or output occurs for more than ~15-20 minutes with no stated reason, stop and report it rather than waiting for the operator to notice and retype "continue." | A run went silent for 3h20min, resumed on "continue," then stalled again for hours with no explanation either time. |
| **Before the first unit of work, grep the full environment and config for unresolved placeholder strings** (`/path/to/`, `<TBD>`, `{{...}}`) and fail loudly if any remain, rather than discovering them mid-job when a stage fails. | A run's `.env` still held the literal `/path/to/...` placeholder at the point it caused a job failure mid-session. |
| **Before advanced installations on a remote machine, check for availability there via module load** | A run spent an hour on installing another CUDA version on an HPC cluster, while the required version could have been loaded in a few seconds by `module load cuda/{version_number}` | 
| **Any constant with a scale — a kernel width, a temperature, a distance cutoff — is checked against the dimensionality it acts on before the first long job**, using the data or the reference distribution itself rather than a default value. | A kernel width of 0.64 in 2,560 dimensions could not resolve the reference distribution against itself. The term it governed stayed constant and gave no gradient; 4.5 GPU-hours trained a model whose regulariser was inactive from step one. |
| **Check the trivial cases first.** Where a method reconstructs, interpolates between or generates from given inputs, verify those inputs reproduce before producing anything new. A failed check does not proceed without a recorded decision. | 54 GPU-hours of candidates were generated between two inputs the model did not reconstruct; one decoded 38 edits from its own latent position. |
| **A tool wrapper reports its own errors; it does not let an exception carry the command line.** A traceback from a failed or timed-out subprocess prints its full argv, which for a remote call includes the private key path and the login account. | A staging call hit its timeout uncaught, so the traceback printed the whole ssh command line into a transcript that was later archived to a shared course directory. The key itself did not leak; its filename, its directory and the account did. |

---

## Additional execution verification

- Before relying on a software environment, record the executable path, runtime version, and dependency versions. Verify that package installation and execution use the same interpreter.
- When reporting resource consumption, reconcile every task and retry against the underlying scheduler or provider records rather than relying on a single summary row.
- Before claiming a problem is fixed, rerun the relevant validation check and retain its output. Distinguish a proposed fix from a verified fix.
- Treat screening thresholds and diagnostic heuristics as limitations to interpret, not automatic proof of experimental success or failure.
