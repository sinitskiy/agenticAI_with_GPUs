#!/usr/bin/env python3
"""Bring a run's emit records off the cluster.

    python eval/fetch_events.py --run-id smoke-01 --dest runs/2026-10-26-smoke
    python eval/fetch_events.py --run-id smoke-01 --dest runs/... --dry-run

`connector.py fetch` pulls three patterns out of `<project_dir>/logs/`:
`*_<jobid>.out`, `telemetry_<jobid>.csv`, `heartbeat_<jobid>.log`
(`runners/hpc.py:248`). The emit records are not among them — they live under
`<project_dir>/runs/<run_id>/events/` and nothing retrieves them, so the
emission half has been writing into a void.

This is that retrieval, and it is deliberately thin. It uses the runner's own
`_run`, which is the same SSH call `fetch` uses, so no new transport, no new
credentials, and every action still lands in the connector's `audit.log`.

Re-running is safe: a file whose local copy already matches byte for byte is
skipped, so this can sit inside a polling loop without rewriting the same data
every thirty seconds.

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONNECTOR = HERE.parent / "agenticAI_with_GPUs" / "compute"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true",
                    help="show RUN_IDs on the cluster and exit; the agent picks "
                         "its own, so this is how you find out what it chose")
    ap.add_argument("--run-id", help="RUN_ID the job was given")
    ap.add_argument("--dest", type=Path,
                    help="local run directory; events land in <dest>/events/")
    ap.add_argument("--remote-dir", default=None,
                    help="default: <project_dir>/runs/<run_id>/events")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="for polling loops")
    args = ap.parse_args()

    if not (CONNECTOR / "connector.py").is_file():
        print(f"no connector at {CONNECTOR}", file=sys.stderr)
        return 2

    sys.path.insert(0, str(CONNECTOR))
    from connector import load_runner           # noqa: E402

    be = load_runner(None)
    # project_dir is assigned in connect(), not __init__, so read the config.
    project_dir = be.cfg.get("project_dir", "$HOME/hpcjobs")

    if args.list:
        be.connect()
        # newest first, with event counts, so a run that has started emitting is
        # distinguishable from one that only has a directory
        # Look in both places an agent might put RUN_DIR. S17 says to use
        # <project_dir>/runs, but S16 tells it to work under a run-unique root
        # and the GPU guidance pushes large work onto /scratch, so a run that
        # followed one rule and not the other would otherwise be invisible.
        roots = [f"{project_dir}/runs", "/scratch/$USER"]
        out = be._run(
            "for r in " + " ".join(roots) + "; do "
            "  for d in $(ls -1dt \"$r\"/*/ 2>/dev/null); do "
            "    [ -d \"$d/events\" ] || [ -d \"$d/designs\" ] || continue; "
            "    n=$(ls \"$d/events\"/*.jsonl 2>/dev/null | wc -l); "
            "    t=$(date -r \"$d\" '+%Y-%m-%d %H:%M' 2>/dev/null); "
            "    echo \"$n|$t|$(basename \"$d\")|$r\"; done; done",
            check=False, action="fetch").stdout.strip()
        if not out:
            print(f"no run directories under {project_dir}/runs/")
            return 1
        print(f"{'events':>7}  {'modified':<17} {'RUN_ID':<28} under")
        off_default = False
        for line in out.splitlines():
            n, t, name, root = (line.split("|", 3) + ["", "", "", ""])[:4]
            print(f"{n:>7}  {t:<17} {name:<28} {root}")
            if root and not root.endswith("/runs"):
                off_default = True
        print("\nthen:  python eval/fetch_events.py --run-id <RUN_ID> --dest runs/<name>")
        if off_default:
            print("       a run outside <project_dir>/runs also needs "
                  "--remote-dir <that path>/events")
        return 0

    if not args.run_id or not args.dest:
        print("--run-id and --dest are required (or use --list)", file=sys.stderr)
        return 2

    remote = args.remote_dir or f"{project_dir}/runs/{args.run_id}/events"

    if args.dry_run:
        print(f"would list {remote}/*.jsonl")
        print(f"would write into {args.dest / 'events'}")
        return 0

    be.connect()
    listing = be._run(f"ls {remote}/*.jsonl 2>/dev/null",
                      check=False, action="fetch").stdout.split()
    if not listing:
        if not args.quiet:
            print(f"no event files at {remote}")
            print("  the job may not have run yet, or RUN_DIR was set elsewhere")
        return 1

    out = args.dest / "events"
    out.mkdir(parents=True, exist_ok=True)
    pulled = skipped = 0
    for path in listing:
        name = path.rsplit("/", 1)[-1]
        body = be._run(f"cat {path}", check=False, timeout=180, action="fetch").stdout
        local = out / name
        if local.exists() and digest(local.read_text(encoding="utf-8")) == digest(body):
            skipped += 1
            continue
        local.write_text(body, encoding="utf-8")
        pulled += 1
        if not args.quiet:
            lines = body.count("\n")
            print(f"  {name}  {lines} record(s)")

    if not args.quiet:
        print(f"\n{pulled} file(s) written, {skipped} unchanged  ->  {out}")
        print(f"next:  python eval/record.py {args.dest} -o eval/out/records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
