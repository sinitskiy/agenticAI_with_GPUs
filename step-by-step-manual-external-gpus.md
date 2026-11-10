# Running agentic AI on external GPUs: step by step

This is the part of the manual for runs that send work to a GPU outside your laptop. In our case
that is the Takeda and Gilead projects. It follows on from the general manual,
[`step-by-step-manual.md`](step-by-step-manual.md): do its Parts 1 and 2 first, so that Claude Code
is set up and you have an empty workspace folder.

**What this manual does:** it puts the GPU connector into your workspace and checks that it can
reach the GPUs. The connector is the code in this repository. The AI uses it to submit jobs, watch
them and fetch their results, with no human at the shell.

**Time:** about 15 minutes, most of it the SSH key.

When you finish Part 4, go back to your project's manual (`step-by-step-manual-this-project.md` in
the project's repository) to get the input files. Parts 5 and 6 are for while the run is going.

---

## What is in this manual

| | |
|---|---|
| [Which backend](#which-backend) | Explorer works; AWS is in progress |
| [Part 1: Check your accounts](#part-1-check-your-accounts) | Explorer account and Slurm account |
| [Part 2: Get the connector](#part-2-get-the-connector) | download it into your workspace |
| [Part 3: Set up your SSH key](#part-3-set-up-your-ssh-key) | so the connector can log in without a password |
| [Part 4: Create the connector's config file](#part-4-create-the-connectors-config-file) | and check it all works |
| [Part 5: Check it is really running](#part-5-check-it-is-really-running) | `audit.log`, `jobs.jsonl`, and known connector quirks |
| [Part 6: If you run out of quota](#part-6-if-you-run-out-of-quota) | check the cluster before resubmitting |
| [AWS](#aws) | placeholder |
| [If something goes wrong](#if-something-goes-wrong) | where to look, by symptom |

---

## Which backend

| Backend | Status | Covered here |
|---|---|---|
| **Explorer** (Northeastern's HPC cluster, Slurm) | Works end to end | Parts 1 to 6 |
| **AWS** | In progress: the connector's AWS backend does not work yet | [AWS](#aws) |

Unless you have been told otherwise, use Explorer. Parts 1 to 6 assume it.

---

## Part 1: Check your accounts

You need two things. **If you are on this capstone, you already have both**; they come with the
course. Check them rather than requesting them.

1. **An Explorer account.** Check yours with the test below.
2. **Membership in the Slurm account** for your project. If `sbatch` later rejects your jobs with
   `Invalid account`, this is what is missing; ask the administrator for the allocation.

### Check your Explorer account

Open PowerShell (Windows) or Terminal (macOS) and run this command, replacing `j.doe` with your NEU
email prefix:

```
ssh j.doe@login.explorer.northeastern.edu
```

It asks for your **NEU password**. That is expected at this stage. Nothing appears as you type the
password, not even dots. That is normal; type it and press Enter.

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

## Part 2: Get the connector

The connector goes **inside your workspace folder**, as a folder named exactly
`agenticAI_with_GPUs`:

```
my-run\                       <- your workspace
└── agenticAI_with_GPUs\      <- this repository
```

![The connector repository](docs/images_for_manual/08-connector-repo.png)

There are two ways to get it. **If you have never used git, take route A.**

**Route A: download a ZIP. No extra software.**

1. Sign into GitHub and open [the repository](https://github.com/sinitskiy/agenticAI_with_GPUs).
2. Click the green **Code** button, then look for the **Download ZIP** option.
3. Unzip it **into your workspace folder**. You will get a folder called
   `agenticAI_with_GPUs-main`. Rename it to `agenticAI_with_GPUs`.

> `[SCREENSHOT 09-download-zip.png: the green Code button open, with Download ZIP highlighted]`

> To extract a zip file into a specific folder, first click the downloaded zip file to open it.
> Then click **Extract All** on the menu that pops up. A window showing a file path appears: click
> **Browse** and choose your workspace folder.

**Route B: clone from inside VS Code. Keeps the version number.**

1. In VS Code press `Ctrl+Shift+P`, type `Git: Clone`, press Enter.
2. Paste `https://github.com/sinitskiy/agenticAI_with_GPUs` and choose your **workspace folder**
   as the location.
3. If VS Code says git is not installed, it will offer to install it. Accept, then repeat.

Route B is worth the extra two minutes if you can manage it: it records exactly which version you
ran, which the run report asks for. Route A gives you working software but no version record, so
write down the date you downloaded it.

> The connector also holds the shared instruction files the AI reads (`AGENTS_general.md`,
> `AGENTS_gpu.md`, `AGENTS_hpc.md`). You do not open them yourself; your project's input file tells
> the AI to read them. **Do not edit them.**

---

## Part 3: Set up your SSH key

The connector logs in to Explorer for the AI, so it needs a key instead of your password. The
runbook in this repository has the full procedure.

1. Follow **[`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) section 1** to set up your SSH key.
   Stop when `ssh explorer hostname` prints `explorer-01`, `explorer-02` or similar, without
   asking for a password.

   > Windows users: do not skip the `tr -d '\r'` in the command. Without it the key silently
   > fails and the error message tells you nothing.

   > **Step 1c creates a file; it is not a command.** Do not paste the `Host explorer` block into
   > PowerShell. If you did and got a screen of red errors, nothing is broken: use the create-file
   > command in step 1c instead.

   > **Set up the key on the machine the AI will run on.** If you run Claude in a GitHub
   > Codespace or a dev container rather than directly on your laptop, that is a separate machine
   > and needs its own key. Repeat steps 1a–1b in a terminal inside it (runbook section 5).

> `[SCREENSHOT 10-ssh-works.png: terminal showing ssh explorer hostname returning explorer-01 (or another explorer-0N) with no password prompt]`

If anything fails here, the runbook's section 6 is a troubleshooting table covering the common
causes. Work through that before asking for help.

---

## Part 4: Create the connector's config file

The connector needs a settings file that is **not** included in the download. Make it by copying
the example, in File Explorer:

1. Open `my-run\agenticAI_with_GPUs\compute\`.
2. Right-click `connector_config.example.json` → **Copy**, then right-click empty space → **Paste**.
3. Rename the copy to exactly `connector_config.json`. Delete the words `.example` and the
   ` - Copy` Windows adds.
4. Open it in Notepad and fill in your Explorer username (`user`) and your Slurm account
   (`account`) in the `hpc` section.

> Windows hides file extensions by default, which makes this step confusing. In File Explorer turn
> on **View → Show → File name extensions** first, so you can see what you are renaming.

Then check it works. In a terminal, from `my-run\agenticAI_with_GPUs\compute\`, run:

```
python connector.py check
```

Stop when it passes.

> **For more detail, see the runbook.** [`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) section
> 5a covers this file and the connector commands, and its table at section 8 lists every field it
> holds: host, user, key path, account, partition, and the cache locations. Section 6 is a
> troubleshooting table if `python connector.py check` does not pass.

**The connector is ready.** Go back to your project's manual to get the input files.

---

## Part 5: Check it is really running

Do not judge progress from the chat window. The connector keeps its own record, and that is what
to look at. Two files appear in `agenticAI_with_GPUs\compute\` once work starts:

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

### Known Explorer behaviours that look wrong but are not

> **CPU-only helper jobs may silently allocate a GPU.** The connector passes `--partition`,
> `--gres` and `--time` as command-line flags, which override `#SBATCH` directives in the script.
> The cost is small but the job headers become false and wall-clock may be silently capped at 10
> minutes instead of what the script requested. This is a known connector defect; CPU-only helper
> jobs need the partition and gres flags passed explicitly in the connector call.

> **`sacct -S` reads the cluster's local time, not UTC.** If a harvest script uses a hardcoded
> window, it may drop early charges. Any GPU-hour total built from a narrow `sacct` window is
> silently too low. Use `sacct -S today` or check the window covers the full run.

---

## Part 6: If you run out of quota

This adds one step to
[Part 5 of the general manual](step-by-step-manual.md#part-5-if-you-run-out-of-quota).

**Nothing on the cluster is lost.** The jobs keep running without you, and every job ID was written
to `jobs.jsonl` at submission, so the work can be picked up again.

But while you were locked out, some of those jobs will have finished. If the AI resumes and
resubmits them, you pay for the same work twice out of a budget that is already capped. So when you
continue the session, send this first:

```
Before continuing, check the cluster for jobs already submitted and what state they are in.
Do not resubmit anything that already ran.
```

The job IDs are in `agenticAI_with_GPUs\compute\jobs.jsonl`, and the connector can read their
status back from the scheduler, so nothing depends on what the AI remembers.

---

## AWS

**In progress.** The connector's AWS backend (`compute/runners/aws.py`) is a stub and does not work
yet, and the AI's instructions for it (`AGENTS_aws.md`) are a placeholder. Use Explorer for now.
This section will be filled in when the backend is ready.

---

## If something goes wrong

| Where it broke | Look here |
|---|---|
| SSH, keys, passwords | [`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) section 6 |
| `python connector.py check` fails | [`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) sections 5a and 6 |
| `sbatch` says `Invalid account` | Part 1: you are not in the project's Slurm account |
| Jobs stuck pending, or landing on the wrong GPU | [`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) sections 2 and 6 |
| No job ID in `audit.log` | The work never reached the cluster; read the failing line's command |
| GPU-hour total looks too low | Check the `sacct` window covers the full run, see Part 5 |
| A CPU job's header says it had a GPU | Known connector defect, see Part 5 |

---

*Originally part of the Takeda project's step-by-step manual, written by Venkat Neelraj Nitta,
17 Oct 2026, and updated by Kinshuk Singh, 29 Oct 2026. Split out by Venkat Neelraj Nitta,
Nov 2026. Screenshots are in `docs/images_for_manual/`.*
