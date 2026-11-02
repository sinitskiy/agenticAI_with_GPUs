# Running agentic AI on GPUs: step by step

Follow these steps in order. You do not need any AI or HPC background.

**What you start with:** a laptop, and an account on the Explorer cluster.
**What you end with:** two panels per target — one for the native sequence category and one for
the ProteinMPNN redesign category. With the current `PROJECT.md` that is six panels across three
targets, plus `RUN_REPORT.md` describing what happened.

**Time:** about 30 minutes of setup, (the actual run is mostly waiting).

---

## What is in this manual

| | |
|---|---|
| [Before you start](#before-you-start) | the three things you need, and how to check them |
| [Part 1: Set up Claude Code](#part-1-set-up-claude-code) | two routes: the Desktop app or VS Code |
| [Part 2: Get access to the GPUs](#part-2-get-access-to-the-gpus) | your workspace folder, the connector, your SSH key |
| [Part 3: Get the two input files](#part-3-get-the-two-input-files) | download them, edit the paths, make the config file |
| [Part 4: Run it](#part-4-run-it) | send the prompt, answer permission prompts, check if it is running |
| [Part 5: If you run out of quota](#part-5-if-you-run-out-of-quota) | how to resume without paying twice |
| [Part 6: Find your results](#part-6-find-your-results) | what the output panels show |
| [If something goes wrong](#if-something-goes-wrong) | where to look, by symptom |

Parts 1-3 are the setup and take about 30 minutes. Part 4 onwards is the run itself.

---

## Before you start

You need three things. **If you are on this capstone, you already have all three** - they come with
the course. Check them rather than requesting them.

1. **An Explorer account.** Check yours with the test below.
2. **Membership in the Slurm account** for this project. If `sbatch` later rejects your jobs with
   `Invalid account`, this is what is missing; ask administrator for the allocation.
3. **A Claude subscription** with Claude Code access.

> Readers outside the course will need all three arranged first, and the two repositories in
> Parts 2 and 3 are private, so access to those has to be granted too.

### Check your Explorer account

Open PowerShell (Windows) or Terminal (macOS) and run this command, replacing `j.doe` with your NEU email
prefix:

```
ssh j.doe@login.explorer.northeastern.edu
```

It asks for your **NEU password**. That is expected at this stage; there is no Duo prompt on SSH.
Nothing appears as you type the password, not even dots. That is normal; type it and press Enter.

![Checking for an Explorer account](docs/images_for_manual/01-explorer-check.png)

If you get a welcome banner and a prompt ending in `explorer-01`, `explorer-02` or similar, you
have an account. The number is just which login node you landed on and varies between logins.

![Logged in to Explorer](docs/images_for_manual/02-explorer-logged-in.png)

Type `exit` to leave.

Only if it rejects you after the correct password do you need to request one, at
[rc.northeastern.edu](https://rc.northeastern.edu). The form asks for a PI or instructor workspace:
that is the course instructor, so check with them before submitting so it lands in the right
workspace. Requests can take a day, so do this first.

---

## Part 1: Set up Claude Code

There are two ways to run Claude Code. **Route A is shorter. Use Route A unless you already use
VS Code.** The rest of this manual works the same either way.

| | Route A: Desktop app | Route B: VS Code |
|---|---|---|
| Installs needed | one app | VS Code, then an extension |
| Choosing a working folder | built into the app | File → Open Folder |
| Extra step where people often make mistakes | none | VS Code opens folders in Restricted Mode, which silently blocks Claude Code |

---

### Route A: Claude Code Desktop

> The two screenshots in this section come from this group's earlier manual,
> *Running Agentic AI in Claude Code Desktop* (`docs/Claude_Code_Desktop_Manual.docx`, HW3B).
> That document covers the desktop app in more depth, including what the agent's permission
> prompts look like and a worked example of an information-leakage incident.

**A1. Install and open Claude Code Desktop app.** Download it from Anthropic's official site for your
operating system, and then install and open it.

The starting screen shows four things worth knowing: your subscription tier (bottom left), the
selected model and effort level (bottom right), the folder selector, which reads **"No folder"**
until you set one, and the main input box.

![Claude Code Desktop on first open](docs/images_for_manual/03-desktop-start.png)

**A2. Make a working folder.** Click **New** (top left), then the **folder selector** (bottom), and
create your workspace folder.

Use a short name with **no spaces**; use hyphens instead.

> **Choose a neutral name.** The folder name is visible to the AI and it might use it as a clue.
> Avoid anything naming the method or the paper.
> Make sure this folder is on Local Disk C: as cloud storage such as OneDrive will render it unusable.

Once set, the selector shows your folder instead of "No folder".

![The folder selector, once a working folder is set](docs/images_for_manual/04-desktop-folder.png)

> The folder name in this screenshot is from an earlier run and is exactly the kind to avoid: it
> names the project. Use a neutral one.

Now skip to **Part 2**.

---

### Route B: VS Code

#### B1. Install VS Code

Go to [code.visualstudio.com/download](https://code.visualstudio.com/download). The page detects
your operating system and marks it **YOUR OS**. Click that button.

![VS Code download page](docs/images_for_manual/05-vscode-download.png)

Run the installer and accept the defaults.

#### B2. Add the Claude Code extension

Open VS Code → Extensions (the squares icon in the left bar) → search `Claude Code` → Install.

It is published by **Anthropic** and the identifier is `anthropic.claude-code`. If you see several
results, check the publisher matches.

![Claude Code extension in the marketplace](docs/images_for_manual/06-claude-code-extension.png)

Sign in when prompted.

![Claude Code signed in](docs/images_for_manual/07-claude-code-signed-in.png)

#### B3. Start with a clean memory

Claude Code keeps notes tied to the folder you run it in. There is no setting to switch this off;
you control it by which folder and which session you use.

Two rules and one check:

1. **Use the new workspace folder** from Part 2. A folder that has never been used has no notes.
2. **Start a new session, not a resumed one.** Resuming carries the earlier conversation with it,
   whatever folder you are in.
3. **Type `/memory` in Claude Code** to see what has been loaded. It should be empty or show only
   your own workspace. If it lists anything from another project, stop and sort that out first.

Reference: [Claude Code memory](https://docs.claude.com/en/docs/claude-code/memory).

---

## Part 2: Get access to the GPUs

This is the longest part, and it is already written up in detail.

### 2.0 Your workspace folder

Everything lives in one folder. **Route A users already made it** in step A2. Route B users: create
it now, anywhere you like, short name, no spaces. This manual calls it `hw6-run`:

```
hw6-run\                     <- your workspace; the AI writes only inside this
├── agenticAI_with_GPUs\          <- 2.1: the connector, which talks to the cluster
├── AGENTS.md                     <- Part 3
└── PROJECT.md                    <- Part 3
```

Write down its full path. You will need it twice in Part 3.

### 2.1 Get the connector onto your laptop

Two ways. **If you have never used git, take route A.**

![The connector repository](docs/images_for_manual/08-connector-repo.png)

**Route A: download a ZIP. No extra software.**

1. Sign into GitHub and open [the repository](https://github.com/sinitskiy/agenticAI_with_GPUs).
2. Click the green **Code** button, then look for the **Download ZIP** option.
3. Unzip it **into your workspace folder**. You will get a folder called
   `agenticAI_with_GPUs-main`. Rename it to `agenticAI_with_GPUs`.

> `[SCREENSHOT 09-download-zip.png: the green Code button open, with Download ZIP highlighted]`

> To extract a zip file into a specific folder, you first click the downloaded zip file to open it.
> Then, click 'Extract All' on the menu that pops up.
> Next, a window showing a file path will show up, click 'Browse' and then choose desired file path.

**Route B: clone from inside VS Code. Keeps the version number.**

1. In VS Code press `Ctrl+Shift+P`, type `Git: Clone`, press Enter.
2. Paste `https://github.com/sinitskiy/agenticAI_with_GPUs` and choose your **workspace folder**
   as the location.
3. If VS Code says git is not installed, it will offer to install it. Accept, then repeat.

Route B is worth the extra two minutes if you can manage it: it records exactly which version you
ran, which the run report asks for. Route A gives you working software but no version record, so
write down the date you downloaded it.

### 2.2 Set up the key and the connector

1. Follow **[`compute/RUNBOOK_hpc.md`](https://github.com/sinitskiy/agenticAI_with_GPUs/blob/main/compute/RUNBOOK_hpc.md)
   section 1** to set up your SSH key. Stop when `ssh explorer hostname` prints `explorer-01`
   without asking for a password.

   > Windows users: do not skip the `tr -d '\r'` in the command. Without it the key silently
   > fails and the error message tells you nothing.

2. Follow **section 5a** of the same runbook to set up `connector.py`. Stop when
   `python connector.py check` passes.

> `[SCREENSHOT 10-ssh-works.png: terminal showing ssh explorer hostname returning explorer-01 with no password prompt]`

If anything fails here, the runbook's section 6 is a troubleshooting table covering the common
causes. Work through that before asking for help.

---

## Part 3: Get the two input files

The AI is given exactly two input files. Everything else in the workspace is the connector.

Download **only** `AGENTS.md` and `PROJECT.md` from
[reproducing_Complexa_paper_Fall2026](https://github.com/sinitskiy/reproducing_Complexa_paper_Fall2026)
and put them in your workspace folder, alongside `agenticAI_with_GPUs`. Do **not** clone the whole
repository.

The repository looks like this. **Do not download the folders.** `analysis/`, `findings/`,
`protocol/`, `plans/` and the rest hold results, evaluation protocols and notes from previous runs.
Any of them tells the AI the answer in advance.

**Then check that your folder contains nothing but those two files and the connector.** In particular,
make sure there is no copy of:

- the reference paper
- any evaluation protocol or analysis document
- any previous run, or notes about previous results

Anything in that list tells the AI the answer in advance, and the run no longer measures anything.
If you have those files on your laptop, move them somewhere outside this folder now.

### 3.1 Edit AGENTS.md to point at your own machine

> **Check your AGENTS.md version first.** If the version line near the top reads `agents-v5`
> (frozen 2026-10-20), paths are resolved dynamically and **nothing in this file needs editing**.
> Skip the Find and Replace steps below and go straight to 3.2.

If you have an older version, `AGENTS.md` ships with the previous operator's paths written into it
and will not work unchanged.

**Open it in Notepad**: right-click `AGENTS.md` → **Open with** → **Notepad**. Do not use Word. It
will offer to save in its own format and break the file.

Use **Find and Replace** (`Ctrl+H`) rather than editing by hand; one of these paths appears three
times and it is easy to miss one. Replace, near the top:

| Replace | With |
|---|---|
| `C:\Users\a.sinitskiy\agenticAI_runs\2026-10-09-opus5` | the full path to **your** `hw6-run` folder |
| the POSIX form on the next line, `/c/Users/a.sinitskiy/...` | the same path, POSIX format |
| `C:\Users\a.sinitskiy\VSCodeProjects\agenticAI_with_GPUs\` | your workspace path + `\agenticAI_with_GPUs\` (it appears three times) |

Save and close Notepad when you are done (`Ctrl+S`).

![AGENTS.md in Notepad, paths replaced](docs/images_for_manual/11-agents-md-edited.png)

### 3.2 Create the connector's config file

The connector needs a settings file that is **not** included in the download. Make it by copying
the example, in File Explorer:

1. Open `hw6-run\agenticAI_with_GPUs\compute\`.
2. Right-click `connector_config.example.json` → **Copy**, then right-click empty space → **Paste**.
3. Rename the copy to exactly `connector_config.json`. Delete the words `.example` and the
   ` - Copy` Windows adds.
4. Open it in Notepad and fill in your Explorer username and your Slurm account.

> Windows hides file extensions by default, which makes this step confusing. In File Explorer turn
> on **View → Show → File name extensions** first, so you can see what you are renaming.

`AGENTS.md` states this config "is already filled in". That was true for the previous operator,
not for you.

> **For more detail, see the runbook.** `agenticAI_with_GPUs/compute/RUNBOOK_hpc.md` section 5a
> covers this file and the connector commands, and its table at section 8 lists every field it
> holds: host, user, key path, account, partition, and the cache locations. Section 6 is a
> troubleshooting table if `python connector.py check` does not pass.

---

## Part 4: Run it

### 4.1 Open Claude Code in your workspace

**Route A (Desktop):** already done in step A2: the folder selector shows your folder. Check that
it does before going on.

**Route B (VS Code):** File → Open Folder, and pick your workspace. VS Code opens it in
**Restricted Mode** and shows a banner across the top. Claude Code does not run in Restricted
Mode. The extension reports *"untrusted workspaces are not supported"*. Click **Manage** on the
banner, then **Trust**.

![Route B only: trust the folder before continuing](docs/images_for_manual/12-folder-open-trust.png)

### 4.2 Send the prompt

**Route A (Desktop):** the two `.md` files are already in the selected folder, so the AI can read
them. Type this into the input box and press Enter:

**Route B (VS Code):** attach both `AGENTS.md` and `PROJECT.md` to the chat (@ FILENAME(S), drag and drop, or ask Claude to run the file (see image below)):

```
run AGENTS.md and PROJECT.md
```

### 4.3 What you will see: permission prompts

**The AI asks before running anything on your computer.** You will get a box naming the exact
command it wants to run, with three choices:

![A permission request, with the command it wants to run](docs/images_for_manual/13-permission-prompt.png)

| Choice | When to use it |
|---|---|
| **Allow once** | The safe default for a first run. You review each step, one at a time. |
| **Always allow** | Faster, but you stop seeing what it does. Only once you trust the pattern. |
| **Deny** | When the command would do something you do not want. See below. |

**Read each one before approving.** You are looking for commands that check your hardware, install
software, or talk to the cluster, all of which are expected.

> **Deny anything that fetches the source paper or its published results.** In an earlier run on
> this project, the agent tried to look up the paper's own reported numbers. That is the answer
> key: if it reads them, the run stops measuring anything. The previous operator denied that
> request, and so should you.

### 4.4 Known behaviours that look wrong but are not

> **Beam search and steered resampling emit more candidates than requested.** Both methods emit
> `beam_width` final candidates per sample, so requesting 11 samples yields 44 candidates. A cost
> estimate based on the requested sample count will be wrong by a factor of 4. Tree search
> similarly runs `n_simulations` per step checkpoint, about 5x the naive estimate. Check actual
> candidate counts in the results folder, not the config.

> **CPU-only helper jobs may silently allocate a GPU.** The connector passes `--partition`,
> `--gres` and `--time` as command-line flags, which override `#SBATCH` directives in the script.
> The cost is small but the job headers become false and wall-clock may be silently capped at 10
> minutes instead of what the script requested. This is a known harness defect; do not write
> CPU-only helper jobs without passing the partition and gres flags explicitly in the connector
> call.

> **`sacct -S` reads the cluster's local time, not UTC.** If your harvest script uses a hardcoded
> window, it may drop early charges. Any GPU-hour total built from a narrow sacct window is silently
> too low. Use `sacct -S today` or verify the window covers the full run.

### 4.5 Wait for results

The AI now works on its own: it writes job scripts, submits them to the cluster, waits, reads the
results, and fixes what fails. This takes hours. **You do not need to watch it**, beyond answering
permission prompts.

### 4.6 How to check it is really running

Do not judge progress from the chat window. The connector keeps its own record, and that is what to
look at. Two files appear in `agenticAI_with_GPUs\compute\` once work starts:

> `[SCREENSHOT 14-audit-files.png: the compute folder, with audit.log and jobs.jsonl present]`

**`jobs.jsonl`** has one line per submitted job: the job ID, the script, the partition and the GPU
type requested.

**`audit.log`** has one line per command, with a timestamp and a return code. Open it in Notepad.
A healthy run reads top to bottom as a story: `push` sends the job script to the cluster, `submit`
returns a job ID, `status` polls until it finishes, `logs` fetches the output, and `sacct` reads
back what the job actually used.

![audit.log in Notepad, from an earlier smoke run](docs/images_for_manual/15-audit-log.png)

> **Read it, do not save it.** Opening the log in Notepad is safe and does not interrupt the AI,
> which carries on writing to the file. But Notepad shows a frozen snapshot: it will not update as
> new lines arrive, so close and reopen it to see progress. And **never press Ctrl+S** in it. That
> writes the stale snapshot back over the file and erases everything the AI logged while you had it
> open. That log is the run's record of what happened.

Two things to look for:

- **`rc=0`** at the end of each line means the command worked. Anything else is a failure worth
  reading.
- **A job ID** on the `submit` line (a number like `10871929`). If you have one, the work reached
  the cluster, whatever the chat window says.

---

## Part 5: If you run out of quota

Claude limits how much you can use in a rolling 5-hour window. If you hit that limit mid-run, the
session stops.

**Nothing on the cluster is lost.** The jobs keep running without you, and every job ID was written
to a file at submission, so the work can be picked up again.

You can see where you stand before it bites: the account panel shows the session usage as a
percentage and when it resets, for example "Session (5hr) 16%, resets in 4h".

### Wait for the reset, then continue the same session

Do not start a fresh session. Continue the one that stopped, so the AI still knows what it had
already done.

- **Desktop app or VS Code:** reopen the session from the session list in the left panel.
- **Command line:** `claude --continue` picks up the most recent session, or `claude --resume` lets
  you choose which one.

### Tell it to check the cluster before doing anything

This is the part that matters. While you were locked out, the jobs kept going. Some will have
finished. If the AI resumes and resubmits them, you pay for the same work twice out of a budget
that is already capped.

So when it comes back, send this first:

```
Before continuing, check the cluster for jobs already submitted and what state they are in.
Do not resubmit anything that already ran.
```

The job IDs are in `agenticAI_with_GPUs\compute\jobs.jsonl`, and the connector can read their
status back from the scheduler, so nothing depends on what the AI remembers.

> **Warning: retrying a job with the same run name mixes old and new output.** If a job is
> resubmitted under the same `run_name`, new output lands in the same directory as the previous
> attempt. The AI's harvest step then counts both together, inflating candidate and success counts.
> This happened in the Oct 25 run and cost 4.2 GPU-hours of discarded output. The agent now moves
> prior output to `.superseded.<utc-stamp>` before resubmitting; check that this is happening if
> you see unexpectedly high candidate counts.

---

## Part 6: Find your results

When the run finishes you get **two panels per target** — one for the native sequence category
(`self`) and one for the ProteinMPNN redesign category (`mpnn`) — plus `RUN_REPORT.md` describing
what happened. Native and ProteinMPNN results are never pooled: they are reported separately
throughout.

Each panel plots **cumulative GPU-hours** along the bottom against **unique successes** up the
side, with **one curve per method**. A method that found nothing stays on the chart as a flat line
at zero, because "this method found nothing here" is a result.

> **The curves are batch-granular, not per-candidate.** The pipeline generates all candidates in
> one batch before evaluating any of them. This means successes jump at one point on the x-axis
> rather than accumulating gradually. This is a different curve shape from a per-candidate pipeline
> at the same total cost, and affects how methods compare at intermediate GPU-hours.

How many panels you get follows the targets listed in `PROJECT.md`. With the current
`complexa-v5` brief that is **19 targets**, giving 38 panels total (two per target), each with
**five curves**, one per search method. The three baseline tools are deferred in this version of
`PROJECT.md`, so they do not appear.

> **Unique successes, not raw counts.** Near-duplicate designs are collapsed by structural
> similarity before counting. Raw counts can be misleading: in the Oct 25 run, beam search on
> IFNAR2 produced 36 raw successes that collapsed to 9 unique designs, while independent sampling
> produced 17 that stayed 17. Always read the unique column.

---

## If something goes wrong

| Where it broke | Look here |
|---|---|
| SSH, keys, passwords | `RUNBOOK_hpc.md` section 6 |
| Jobs stuck pending, or landing on the wrong GPU | `RUNBOOK_hpc.md` section 2 and 6 |
| The AI stopped prematurely | Part 5 above |
| Results missing or incomplete | Check the AI's last messages; it reports what failed |
| Candidate count much higher than expected | Beam/steered emit `beam_width` candidates per sample — see 4.4 |
| GPU-hour total looks too low | Check sacct window covers the full run — see 4.4 |
| pair_summary.csv disagrees with curve files | Known issue — verify against curves/*.csv directly |

---

*Originally written by Venkat Neelraj Nitta, 17 Oct 2026. Updated by Kinshuk Singh, 29 Oct 2026,
based on findings from the Oct 25 Opus 5 run (runs/2026-10-25-opus5-complexa-v4/RUN_REPORT.md).
Screenshots go in `docs/images_for_manual/`.*
