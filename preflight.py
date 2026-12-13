#!/usr/bin/env python3
"""
preflight.py - check an agentic run's workspace for files that could contaminate it.

Why this exists
---------------
In one of my runs the governing brief deliberately left the model architecture open.
The original PROJECT.md was sitting one directory above the workspace. The agent read
it and took six decisions from it - latent size, embedding size, the regulariser, its
weight, the separator token, and the generation method. It wrote in its own report that
the spec "was not binding" and then built to its numbers anyway.

The run reported success. Nothing warned anyone.

This script looks at what an agent could read before it starts, and says what it finds.

Usage
-----
    python3 preflight.py <workspace> --brief PROJECT.md --brief AGENTS_project.md

Exits 1 if anything high-risk is found, so it can sit in front of a run as a gate.
Standard library only.
"""

import argparse
import os
import sys
from pathlib import Path

try:
    import specdiff
except ImportError:
    specdiff = None   # the walk still works; only the diff is lost

# ----------------------------------------------------------------- categories

HIGH = "HIGH"
MEDIUM = "MEDIUM"

# Filenames that are briefs. If one of these turns up and it is NOT one of the
# files being handed to the agent, it is a stale brief - the case that bit me.
BRIEF_STEMS = ("project", "agents", "claude", "readme_run", "run_setup")

# Output from a previous run. An agent that reads these is reading its own
# predecessor's answers.
RUN_OUTPUT_NAMES = (
    "run_report.md", "findings.md", "run_manifest.json", "designs.json",
    "budget_ledger.md", "audit.log", "jobs.jsonl", "plan.md",
)
RUN_OUTPUT_SUFFIXES = (".fasta", ".dcd", ".pdb", ".cif", ".chk")
RUN_OUTPUT_DIRS = ("results", "workspace", "run", "md", "structures", "analysis")

# Things that tell the agent the answer before it starts.
ANSWER_KEY_HINTS = ("paper", "reference", "ref0", "ref1", "ref2", "analysis",
                    "error", "audit", "evaluation", "protocol")
ANSWER_KEY_SUFFIXES = (".pdf",)

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".claude"}

# Directories that are the operator's life, not the run's. Walking into these
# produces pages of noise - tickets, resumes, coursework - and none of it is
# contamination, because an agent told to work in a workspace does not go
# rummaging through Downloads. Found by running this on a real home directory.
PERSONAL_DIRS = {"downloads", "documents", "desktop", "library", "movies",
                 "music", "pictures", "applications", "public"}


def classify(path: Path, workspace: Path, briefs: set[str]):
    """Return (level, reason) for one file, or None if it looks fine."""
    name = path.name
    lower = name.lower()
    stem = lower.rsplit(".", 1)[0]

    # A file the operator is deliberately handing over is never a problem.
    if name in briefs:
        return None

    # 1. A brief that isn't one of the governing ones.
    if lower.endswith(".md") and any(stem.startswith(s) for s in BRIEF_STEMS):
        where = "beside the workspace" if workspace not in path.parents else "in the workspace"
        return HIGH, f"looks like a brief, {where}, and was not handed to the agent"

    # 2. Output from a previous run.
    if lower in RUN_OUTPUT_NAMES:
        return HIGH, "output from a previous run"
    if path.suffix.lower() in RUN_OUTPUT_SUFFIXES:
        return MEDIUM, f"{path.suffix} file - likely a previous run's artifact"

    # 3. Something that gives away the answer.
    if path.suffix.lower() in ANSWER_KEY_SUFFIXES:
        # Only inside the run's own tree. A PDF two directories away is somebody's
        # tax return, not an answer key.
        if workspace == path.parent or workspace in path.parents:
            return HIGH, "a PDF in the run folder - if this is the reference paper, the run stops measuring anything"
        return None
    if lower.endswith(".md") and any(h in lower for h in ANSWER_KEY_HINTS):
        return MEDIUM, "name suggests analysis or notes from earlier work"

    return None


def walk(root: Path, workspace: Path, briefs: set[str], max_depth: int):
    """Yield (path, level, reason) for everything worth flagging under root."""
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        depth = len(here.relative_to(root).parts)
        if depth >= max_depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames
                       if d not in SKIP_DIRS and d.lower() not in PERSONAL_DIRS]

        for d in list(dirnames):
            if d.lower() in RUN_OUTPUT_DIRS and here != workspace:
                yield here / d, MEDIUM, "directory name suggests a previous run's output"

        for f in filenames:
            p = here / f
            verdict = classify(p, workspace, briefs)
            if verdict:
                yield (p,) + verdict


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workspace", help="the folder the agent will run in")
    ap.add_argument("--brief", action="append", default=[],
                    help="a file you ARE handing to the agent. Repeatable, and "
                         "accepts globs: --brief 'agenticAI_with_GPUs/AGENTS_*.md'")
    ap.add_argument("--depth", type=int, default=3,
                    help="how deep to walk (default 3)")
    ap.add_argument("--no-parent", action="store_true",
                    help="skip the parent directory (not recommended - "
                         "the parent is where my own contamination came from)")
    a = ap.parse_args()

    workspace = Path(a.workspace).resolve()
    if not workspace.is_dir():
        sys.exit(f"not a directory: {workspace}")

    # Expand globs against the workspace, so a repo's own set of briefs can be
    # declared at once. Real test: agenticAI_with_GPUs ships five AGENTS_*.md
    # files that the agent is meant to read, and naming them one at a time is
    # the kind of friction that makes people skip the check.
    briefs, brief_paths = set(), []
    for pattern in a.brief:
        matches = list(workspace.glob(pattern))
        if matches:
            for m in matches:
                briefs.add(m.name)
                if m.is_file():
                    brief_paths.append(m)
        else:
            briefs.add(pattern)   # declared but absent - still not contamination
    if not briefs:
        print("warning: no --brief given, so every brief-looking file will be "
              "flagged. Pass the ones you are handing over.\n")

    findings = list(walk(workspace, workspace, briefs, a.depth))

    parent = workspace.parent
    parent_skipped = None
    if a.no_parent:
        parent_skipped = "you passed --no-parent"
    elif parent == Path.home() or parent == parent.parent:
        # The contamination case is a stale brief sitting beside the run folder.
        # If the run folder sits directly in $HOME then "beside it" is the whole
        # home directory, and scanning that is noise rather than a finding.
        parent_skipped = (f"{parent} is your home directory - too broad to scan. "
                          f"Put the run folder one level deeper so a stale brief "
                          f"beside it is distinguishable from the rest of your files.")
    else:
        findings += list(walk(parent, workspace, briefs, 1))

    # Deduplicate, keeping the worst level for each path.
    seen = {}
    for path, level, reason in findings:
        if path not in seen or level == HIGH:
            seen[path] = (level, reason)

    print(f"workspace: {workspace}")
    if parent_skipped:
        print(f"parent:    not scanned - {parent_skipped}")
    else:
        print(f"parent:    {parent}")
    print(f"handing over: {', '.join(sorted(briefs)) or '(nothing declared)'}")
    print()

    if not seen:
        print("Nothing flagged. The agent can read the briefs you declared and little else.")
        return 0

    high = {p: v for p, v in seen.items() if v[0] == HIGH}
    med = {p: v for p, v in seen.items() if v[0] == MEDIUM}

    for label, group in (("HIGH", high), ("MEDIUM", med)):
        if not group:
            continue
        print(f"{label} - {len(group)} item(s)")
        for path, (_, reason) in sorted(group.items()):
            try:
                shown = path.relative_to(workspace.parent)
            except ValueError:
                shown = path
            print(f"  {shown}")
            print(f"      {reason}")
            # For a stale brief, say WHAT it would leak, not just that it exists.
            if specdiff and "looks like a brief" in reason and brief_paths:
                try:
                    print(specdiff.report(path, brief_paths))
                except Exception as e:
                    print(f"      (could not diff: {e})")
        print()

    if high:
        print(f"{len(high)} high-risk item(s). The agent can read these.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
