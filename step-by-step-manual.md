# Running agentic AI: step by step

This is the part of the manual that applies to **any** agentic AI run on any of our projects. You
do not need any AI or HPC background.

**Start from your project's manual, not this one.** Each project has a
`step-by-step-manual-this-project.md` in its own repository. It tells you which parts of this
manual to follow, in what order, and what is specific to that project: the input files, what the
results look like, and the project's own pitfalls.

If your project sends work to an external GPU, you will also follow
[`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md). Your project's
manual says whether it does.

**Time:** about 15 minutes for the parts in this manual.

---

## What is in this manual

| | |
|---|---|
| [Before you start](#before-you-start) | what you need |
| [Part 1: Set up Claude Code](#part-1-set-up-claude-code) | two routes: the Desktop app or VS Code |
| [Part 2: Make your workspace folder](#part-2-make-your-workspace-folder) | one folder that holds everything the AI sees |
| [Part 3: Keep the answer key out](#part-3-keep-the-answer-key-out) | what must not be in that folder |
| [Part 4: Run it](#part-4-run-it) | send the prompt, answer permission prompts, wait |
| [Part 5: If you run out of quota](#part-5-if-you-run-out-of-quota) | how to resume without starting over |
| [If something goes wrong](#if-something-goes-wrong) | where to look, by symptom |

---

## Before you start

You need **a Claude subscription** with Claude Code access. If you are on this capstone, you
already have one; it comes with the course.

If your project uses external GPUs, you also need an account on the cluster.
[`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md#part-1-check-your-accounts)
shows how to check it.

> Readers outside the course will need these arranged first. The repositories these manuals link
> to are private, so access to those has to be granted too.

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
> *Running Agentic AI in Claude Code Desktop* (`Claude_Code_Desktop_Manual.docx` in this
> repository, HW3B). That document covers the desktop app in more depth, including what the
> agent's permission prompts look like and a worked example of an information-leakage incident.

**A1. Install and open Claude Code Desktop app.** Download it from Anthropic's official site for
your operating system, and then install and open it.

The starting screen shows four things worth knowing: your subscription tier (bottom left), the
selected model and effort level (bottom right), the folder selector, which reads **"No folder"**
until you set one, and the main input box.

![Claude Code Desktop on first open](docs/images_for_manual/03-desktop-start.png)

**A2. Make a working folder.** Click **New** (top left), then the **folder selector** (bottom), and
create your workspace folder. [Part 2](#part-2-make-your-workspace-folder) says how to name it.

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

1. **Use a new workspace folder** (Part 2). A folder that has never been used has no notes.
2. **Start a new session, not a resumed one.** Resuming carries the earlier conversation with it,
   whatever folder you are in.
3. **Type `/memory` in Claude Code** to see what has been loaded. It should be empty or show only
   your own workspace. If it lists anything from another project, stop and sort that out first.

Reference: [Claude Code memory](https://docs.claude.com/en/docs/claude-code/memory).

---

## Part 2: Make your workspace folder

Everything the AI sees lives in one folder. **Route A users already made it** in step A2. Route B
users: create it now.

- **Short name, no spaces.** Use hyphens instead.
- **Choose a neutral name.** The folder name is visible to the AI and it might use it as a clue.
  Avoid anything naming the method, the paper or the project.
- **Keep it on your local disk** (for example `C:\`). A folder inside OneDrive or another
  cloud-synced folder will not work.

This manual calls it `my-run`. When it is finished it looks like this:

```
my-run\                       <- your workspace; the AI writes only inside this
├── agenticAI_with_GPUs\      <- only if your project uses external GPUs
├── AGENTS_project.md         <- your project's input files:
└── PROJECT.md                   your project's manual says which ones
```

**On recording.** This repository ships `compute/emit.py`, which the AI calls as it works so that
every result is tied to the job that produced it. Your project's `PROJECT.md` says whether to use
it. If it says not to, nothing happens: `emit` only runs when a job calls it, and a run that never
calls it needs no extra setup. If your project does use it, there is still nothing for you to
install — the AI reads the module from the copy of this repository in your workspace.

If your project uses external GPUs, go to
[`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md) now and follow it
to the end. It puts the connector into this folder and checks it can reach the GPUs. Then get your
project's input files, as your project's manual describes, and come back to **Part 3**.

---

## Part 3: Keep the answer key out

**Check that your folder contains nothing but your project's input files and, if you use it, the
connector.** In particular, make sure there is no copy of:

- the reference paper
- any evaluation protocol or analysis document
- any previous run, or notes about previous results

Anything in that list tells the AI the answer in advance, and the run no longer measures anything.
If you have those files on your laptop, move them somewhere outside this folder now.

The same goes for the project's own repository: download only the files your project's manual
names. **Do not clone the whole repository.** Its other folders hold results, evaluation protocols
and notes from previous runs.

**Do not edit the input files.** They work out their own paths.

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

> This screenshot is from an earlier run, before the input files changed names, and its folder name
> names the project. The Restricted Mode banner it is here for is still correct.

### 4.2 Send the prompt

Your project's manual gives the exact prompt. It names the input files, for example:

```
run AGENTS_project.md and PROJECT.md
```

**Route A (Desktop):** the input files are already in the selected folder, so the AI can read
them. Type the prompt into the input box and press Enter.

**Route B (VS Code):** attach the input files to the chat (type `@` and the file name, or drag and
drop them), then type the prompt and press Enter.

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

> **Deny anything that fetches the source paper or its published results.** In an earlier run, the
> agent tried to look up the paper's own reported numbers. That is the answer key: if it reads
> them, the run stops measuring anything. The previous operator denied that request, and so should
> you.

### 4.4 Wait for results

The AI now works on its own: it writes code, runs it, reads the results, and fixes what fails. This
can take hours. **You do not need to watch it**, beyond answering permission prompts.

**Do not judge progress from the chat window.** If your project uses external GPUs, the connector
keeps its own record of every job;
[`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md#part-5-check-it-is-really-running)
shows how to read it.

### 4.5 Check information completeness

A successful AI run does not mean all relevant information was collected.

- Check which sources, files, or datasets the AI used.
- Look for missing information or excluded sources.
- Verify that the information covers the required scope and time period.
- Record important omissions that could affect the results.

### 4.6 Verify results manually

Passing automated tests does not guarantee accurate results.

- Confirm that all expected outputs were generated.
- Review test results and checkpoints.
- Cross-check important findings against reliable sources.
- Look for errors or missing information that automated tests may have missed.

**Document errors before correcting them.**

### 4.7 Document AI errors

Record significant errors so they can be investigated and corrected.

For each error, include:

- **Description:** What went wrong.
- **Consequence:** How it affected the results.
- **Evidence:** Where the error can be observed.
- **Detection:** How the error was identified.
- **Resolution:** Whether it was fixed or remains unresolved.

Where possible, classify errors as information collection, reasoning, execution, or reporting errors.

---

## Part 5: If you run out of quota

Claude limits how much you can use in a rolling 5-hour window. If you hit that limit mid-run, the
session stops.

You can see where you stand before it bites: the account panel shows the session usage as a
percentage and when it resets, for example "Session (5hr) 16%, resets in 4h".

### Wait for the reset, then continue the same session

Do not start a fresh session. Continue the one that stopped, so the AI still knows what it had
already done.

- **Desktop app or VS Code:** reopen the session from the session list in the left panel.
- **Command line:** `claude --continue` picks up the most recent session, or `claude --resume` lets
  you choose which one.

> **If your project uses external GPUs, do one more thing before it continues.** Jobs on the
> cluster keep running while you are locked out, and resubmitting them pays for the same work
> twice.
> [`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md#part-6-if-you-run-out-of-quota)
> gives the message to send first.

---

## If something goes wrong

| Where it broke | Look here |
|---|---|
| Claude Code will not start in VS Code | Restricted Mode, see 4.1 |
| `/memory` shows another project | Part 1, B3 |
| The AI stopped prematurely | Part 5 above |
| SSH, the cluster, the connector, jobs | [`step-by-step-manual-external-gpus.md`](step-by-step-manual-external-gpus.md#if-something-goes-wrong) |
| Results missing or wrong | Your project's manual, then the AI's last messages: it reports what failed |

---

*Originally written by Venkat Neelraj Nitta, 17 Oct 2026, as one manual for the Takeda project.
Updated by Kinshuk Singh, 29 Oct 2026. Split into shared and project-specific parts by Venkat
Neelraj Nitta, Nov 2026. Screenshots are in `docs/images_for_manual/`.*
