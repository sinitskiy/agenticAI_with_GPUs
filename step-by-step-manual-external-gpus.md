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
| [Part 1: Check your accounts](#part-1-check-your-accounts) | Explorer account (via Open OnDemand) and Slurm account |
| [Part 2: Get the connector](#part-2-get-the-connector) | download it into your workspace |
| [Part 3: Set up your SSH key](#part-3-set-up-your-ssh-key) | download the key Research Computing made for you |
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

Go to [ood.explorer.northeastern.edu](https://ood.explorer.northeastern.edu), the Open OnDemand
website. Choose **Northeastern University**, click **Continue**, and sign in with your NEU password
and Duo.

![Open OnDemand login](compute/images/ssh-01-ood-login.png)

If you reach the Open OnDemand dashboard, you have an account. Stay logged in: Part 3 downloads
your SSH key from here.

> **Your NEU password no longer works for SSH.** Since 6 November 2026, Explorer accepts only the
> SSH key Research Computing generated for you. Older guides, including earlier versions of this
> one, tell you to test your account with `ssh` and your password; that now fails with
> `Permission denied (publickey)`.

Only if Open OnDemand rejects you after the correct password do you need to request an account, at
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
> `AGENTS_gpu.md`, `AGENTS_hpc.md`, `AGENTS_explorer.md`). You do not open them yourself; your project's input file tells
> the AI to read them. **Do not edit them.**

---

## Part 3: Set up your SSH key

The connector logs in to Explorer for the AI, so it needs your SSH key. Research Computing has
already made one for you; you download it once and put it on your laptop. The full procedure, for
Windows and macOS, with a screenshot of every step, is
**[`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) section 1**. In short, on Windows:

**1. Download the key.** In Open OnDemand: **Files → Home Directory**, tick **Show Dotfiles**, open
the `.ssh` folder, tick the two files named after you (for example `j.doe-20261027T135720Z` and
`j.doe-20261027T135720Z.pub`) and click **Download**.

![Both key files ticked, Download button](compute/images/ssh-06-ood-download.png)

> **Do not click the file names.** That opens the file in the browser and shows your private key on
> screen. If only one file downloads, that is fine: the one without `.pub` is the one you need.

**2. Move it into your `.ssh` folder and lock it down.** In PowerShell, replacing
`j.doe-20261027T135720Z` with your file's name:

```powershell
Move-Item "$env:USERPROFILE\Downloads\j.doe-20261027T135720Z" "$env:USERPROFILE\.ssh\"
icacls "$env:USERPROFILE\.ssh\j.doe-20261027T135720Z" /inheritance:r /grant:r "${env:USERNAME}:(F)"
```

> **Do not skip the `icacls` line.** Without it, Windows may let other accounts read the key, and
> `ssh` refuses to use it (`UNPROTECTED PRIVATE KEY FILE`).

**3. Point `ssh` at it.** Create or edit `C:\Users\<you>\.ssh\config` as
[runbook section 1c](compute/RUNBOOK_hpc.md#1c-point-ssh-at-the-key) shows, so that it reads:

```
Host explorer
    HostName login.explorer.northeastern.edu
    User j.doe
    IdentityFile ~/.ssh/j.doe-20261027T135720Z
    ServerAliveInterval 60
```

> **Save it (Ctrl+S) before testing.** Notepad shows a dot on the tab until you do.

**4. Test it.** Stop when this prints `explorer-01`, `explorer-02` or similar, without asking for a
password:

```
ssh explorer hostname
```

![A successful ssh explorer hostname](compute/images/ssh-11-fix-permissions-and-verify.png)

> **Set up the key on the machine the AI will run on.** If you run Claude in a GitHub Codespace
> or a dev container rather than directly on your laptop, that is a separate machine and needs its
> own copy of the key (runbook section 5).

If you get `Permission denied (publickey)` or `UNPROTECTED PRIVATE KEY FILE`, see
[If something goes wrong](#if-something-goes-wrong) below.

---

## Part 4: Create the connector's config file

The connector needs a settings file that is **not** included in the download. Make it by copying
the example, in File Explorer:

1. Open `my-run\agenticAI_with_GPUs\compute\`.
2. Right-click `connector_config.example.json` → **Copy**, then right-click empty space → **Paste**.
3. Rename the copy to exactly `connector_config.json`. Delete the words `.example` and the
   ` - Copy` Windows adds.
4. Open it in Notepad and, in the `hpc` section, fill in your Explorer username (`user`), your
   Slurm account (`account`), and the key from Part 3 (`key`, for example
   `"~/.ssh/j.doe-20261027T135720Z"`).

> Windows hides file extensions by default, which makes this step confusing. In File Explorer turn
> on **View → Show → File name extensions** first, so you can see what you are renaming.

> **Already have a `connector_config.json` from before November 2026?** Open it and change only the
> `key` line in the `hpc` section to your new key, for example
> `"key": "~/.ssh/j.doe-20261027T135720Z",`. The connector reads the key from this file, not from
> `~/.ssh/config`, so Part 3 alone does not fix it.

Then check it works. In a terminal, from `my-run\agenticAI_with_GPUs\compute\`, run:

```
python connector.py check
```

Stop when it ends with `OK`. Check that the `target` line shows your own username and Slurm
account:

![python connector.py check passing](compute/images/ssh-14-connector-check-ok.png)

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
| `Permission denied (publickey)` | The config still names your old key, or the edit wasn't saved: fix `IdentityFile` and press Ctrl+S, see Part 3 |
| `WARNING: UNPROTECTED PRIVATE KEY FILE` | Run the `icacls` line from Part 3 |
| `connector.py check`: `SSH key not found` | Set `key` in `connector_config.json` to the new key, see Part 4 |
| Other SSH problems | [`compute/RUNBOOK_hpc.md`](compute/RUNBOOK_hpc.md) section 6, with a screenshot of each key error |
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
