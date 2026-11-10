# Screenshots for the step-by-step manuals

Used by [`step-by-step-manual.md`](../../step-by-step-manual.md) (general) and
[`step-by-step-manual-external-gpus.md`](../../step-by-step-manual-external-gpus.md) (external
GPUs). Project manuals live in each project's own repository and link here; images are kept beside
the manuals that show them, because a private repository's images do not render from another one.

To add one, save it here with the filename below, then replace the matching
`` `[SCREENSHOT nn-...]` `` line in the manual with:

```markdown
![short description](docs/images_for_manual/nn-name.png)
```

## Captured

| File | Shows | Used in |
|---|---|---|
| `01-explorer-check.png` | PowerShell: `ssh <user>@login.explorer.northeastern.edu` at the password prompt | external GPUs, Part 1 |
| `02-explorer-logged-in.png` | Explorer welcome banner and prompt after logging in. IP address blanked | external GPUs, Part 1 |
| `03-desktop-start.png` | Claude Code Desktop on first open: New, No folder, tier, model | general, Route A |
| `04-desktop-folder.png` | Folder selector once a working folder is set | general, Route A |
| `05-vscode-download.png` | VS Code download page, "YOUR OS" marked | general, Route B |
| `06-claude-code-extension.png` | Claude Code extension page, publisher Anthropic | general, Route B |
| `07-claude-code-signed-in.png` | Claude Code panel in VS Code, signed in | general, Route B |
| `08-connector-repo.png` | The connector repository on GitHub | external GPUs, Part 2 |
| `12-folder-open-trust.png` | VS Code Restricted Mode banner (Route B only) | general, 4.1 |
| `13-permission-prompt.png` | A permission request: Deny / Always allow / Allow once | general, 4.3 |
| `15-audit-log.png` | `audit.log` in Notepad: push, submit, status, logs, sacct | external GPUs, Part 5 |

## Still needed

| File | Capture | Goes in |
|---|---|---|
| `09-download-zip.png` | GitHub's green **Code** button open, **Download ZIP** visible | external GPUs, Part 2 |
| `10-ssh-works.png` | Terminal: `ssh explorer hostname` returning `explorer-01` with no password prompt | external GPUs, Part 3 |
| `14-audit-files.png` | The `compute\` folder with `audit.log` and `jobs.jsonl` present | external GPUs, Part 5 |

`11` is not used: it showed an edited `AGENTS.md` from before the manual stopped asking people to
edit it.

## Recapture when convenient

- `04`, `07`, `12` and `13` show workspace folder names that name the project
  (`takeda-complexa-agent…`, `complexa-run`), which the manual tells people to avoid. `04` and `12`
  carry a caption saying so.
- `12` shows `AGENTS.md` in the folder, from before the Takeda brief was split into
  `AGENTS_project.md` and the shared files. The Restricted Mode banner it is there for is still
  correct, so this is cosmetic.

## Where 03, 04 and 13 came from

`03` and `04` were extracted from `Claude_Code_Desktop_Manual.docx` in this repository, the HW3B
desktop manual written by this group. `13` is from the same desktop app and account, from an
earlier run.

## Capture notes

- **Crop to the relevant panel**, not the whole desktop.
- **Blank out anything private** with a solid box, not a blur: IP addresses, email addresses, other
  people's names, paths containing your name.
- PNG, not JPEG. Screenshots of text go blurry as JPEG.
- If a step fails and the fix is interesting, capture the error too. Those belong in the
  troubleshooting sections, which are the parts users will actually need.
