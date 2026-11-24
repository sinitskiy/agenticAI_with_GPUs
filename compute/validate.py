#!/usr/bin/env python3
"""Check a run folder against the schema. Runs on the laptop, before submit.

    python eval/validate.py runs/2026-10-20-opus5
    python eval/validate.py runs/2026-10-20-opus5 --require 2

Four conformance levels, each a thing you can or cannot do with the run:

    0  the log parses and every record carries the envelope
    1  the run declares itself: run_started, rule_declared, run_ended
    2  every score resolves to a design, every design to a job   <- the cost curve
    3  every design hash matches the file on disk                <- reproducibility

This costs no GPU time, so checking is free. That is the argument for running it
at submit rather than at ingest: a wrong field name then fails in seconds,
before any allocation is spent, instead of surfacing three weeks later as a null
that reads exactly like a run which measured nothing.

Exit codes: 0 conforms at the required level, 1 does not, 2 nothing to check.

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emit as runspec  # noqa: E402
# `runspec.py` was a shim over emit and has been removed. The alias is kept so
# the checks below read unchanged: they ask the schema questions, and emit is
# where the schema lives. Note that emit loads the project's profile at import,
# so the kinds it knows about include the project's domain records -- which is
# what makes level 2 checkable at all.


def load_events(root: Path) -> tuple[list[dict], list[str]]:
    """Merge every writer's file into one ordered stream.

    Each job writes its own file, so this is where they come back together.
    A line that will not parse is reported, never skipped silently — a dropped
    line is indistinguishable from work that never happened.
    """
    events, problems = [], []
    files = sorted((root / "events").glob("*.jsonl")) if (root / "events").is_dir() else []
    if not files:                      # tolerate a single flat file too
        flat = root / "events.jsonl"
        files = [flat] if flat.is_file() else []

    for path in files:
        for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                problems.append(f"{path.name}:{n}: unparseable ({exc.msg})")
                continue
            obj["_file"] = path.name
            obj["_line"] = n
            events.append(obj)
    events.sort(key=lambda e: (e.get("utc", ""), e.get("_file", ""), e.get("seq", 0)))
    return events, problems


def level0(events: list[dict]) -> list[str]:
    bad = []
    for e in events:
        where = f"{e['_file']}:{e['_line']}"
        missing = [f for f in runspec.ENVELOPE if f not in e]
        if missing:
            bad.append(f"{where}: envelope missing {', '.join(missing)}")
            continue
        if e["schema"] != runspec.SCHEMA:
            bad.append(f"{where}: schema {e['schema']!r}, expected {runspec.SCHEMA!r}")
        try:
            runspec.check_kind(e["kind"])
            runspec.check_stage(e.get("stage"))
        except runspec.SpecError as exc:
            bad.append(f"{where}: {exc}")
    return bad


def level1(events: list[dict]) -> list[str]:
    bad = []
    kinds = {e.get("kind") for e in events}
    for need in ("run_started", "rule_declared", "run_ended"):
        if need not in kinds:
            bad.append(f"no {need} record")
    ends = [e for e in events if e.get("kind") == "run_ended"]
    for e in ends:
        if e.get("outcome") not in runspec.OUTCOMES:
            bad.append(f"run_ended outcome {e.get('outcome')!r} is not a known outcome")
    if len(ends) > 1:
        bad.append(f"{len(ends)} run_ended records; a run finishes once")
    return bad


def level2(events: list[dict]) -> list[str]:
    """The joins. This level is the success-versus-compute curve."""
    bad = []
    designs = {e["design_id"]: e for e in events if e.get("kind") == "design"}
    jobs = {e.get("job_id") for e in events if e.get("kind") == "job_submitted"}
    rules = {e["rule_id"] for e in events if e.get("kind") == "rule_declared"}

    for e in events:
        where = f"{e['_file']}:{e['_line']}"
        if e.get("kind") == "score":
            if e.get("design_id") not in designs:
                bad.append(f"{where}: score cites design {e.get('design_id')!r}, never registered")
            if rules and e.get("rule_id") not in rules:
                bad.append(f"{where}: score cites rule {e.get('rule_id')!r}, never declared")
        if e.get("kind") == "design":
            if not e.get("job_id"):
                bad.append(f"{where}: design {e['design_id']} carries no job id")
            elif jobs and e["job_id"] not in jobs:
                bad.append(f"{where}: design {e['design_id']} cites job {e['job_id']}, never submitted")
    return bad


def level3(events: list[dict], root: Path) -> list[str]:
    bad = []
    for e in events:
        if e.get("kind") != "design":
            continue
        where = f"{e['_file']}:{e['_line']}"
        path = root / e["path"]
        if not path.is_file():
            bad.append(f"{where}: {e['path']} is recorded but not on disk")
            continue
        h = hashlib.sha256()
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != e["sha256"]:
            bad.append(f"{where}: {e['path']} has changed since it was recorded")
    return bad


def summarise(events: list[dict]) -> str:
    counts: dict[str, int] = {}
    for e in events:
        counts[e.get("kind", "?")] = counts.get(e.get("kind", "?"), 0) + 1
    lines = ["  " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))]
    # Pass rates are reported per rule, never pooled. Two rules scoring the same
    # sequences are two measurements, and a combined figure would hide that.
    by_rule: dict[str, list[dict]] = {}
    for e in events:
        if e.get("kind") == "score":
            by_rule.setdefault(e.get("rule_id") or "(no rule)", []).append(e)
    for rid in sorted(by_rule):
        rows = by_rule[rid]
        ok = sum(1 for e in rows if e.get("success"))
        lines.append(f"  {rid}: {ok} of {len(rows)} sequences pass")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run", type=Path, help="a run folder")
    ap.add_argument("--require", type=int, default=1, choices=(0, 1, 2, 3),
                    help="minimum level to pass (default 1)")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not args.run.is_dir():
        print(f"not a directory: {args.run}", file=sys.stderr)
        return 2

    events, parse_problems = load_events(args.run)
    if not events and not parse_problems:
        print(f"no events under {args.run}  (expected events/*.jsonl)", file=sys.stderr)
        return 2

    checks = [
        ("0  parses, envelope present", parse_problems + level0(events)),
        ("1  run declares itself", level1(events)),
        ("2  joins resolve", level2(events)),
        ("3  artifacts unchanged", level3(events, args.run)),
    ]

    reached = -1
    for i, (name, failures) in enumerate(checks):
        mark = "ok  " if not failures else "FAIL"
        print(f"{mark} level {name}")
        if failures and not args.quiet:
            for f in failures[:12]:
                print(f"       {f}")
            if len(failures) > 12:
                print(f"       ... and {len(failures) - 12} more")
        if failures:
            break
        reached = i

    if not args.quiet and events:
        print(summarise(events))
    print(f"\nreached level {reached}, required {args.require}")
    return 0 if reached >= args.require else 1


if __name__ == "__main__":
    raise SystemExit(main())
