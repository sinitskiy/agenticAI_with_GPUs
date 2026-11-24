#!/usr/bin/env python3
"""Follow a run while it is still going: pull, record, load, repeat.

Run it with `python -u` if you pipe the output anywhere; every print here
already flushes, but the subprocesses it calls do not.

    python eval/watch.py --run-id emit-drip --dest eval/out/emit-drip
    python eval/watch.py --run-id emit-drip --dest eval/out/emit-drip --every 20

Three commands you already have, on a timer:

    fetch_events.py   pull $RUN_DIR/events/ off the cluster
    record.py         rebuild the run record from everything local
    mlflow_load.py    replace the MLflow run in place

Nothing is pushed from the cluster, because a compute node cannot reach your
laptop. Every path is this process going and looking.

Thirty seconds is not a compromise. `sacct` lags job completion by seconds to a
minute, so polling faster adds SSH traffic to a shared login node without
showing anything sooner.

Ctrl-C stops watching, not the run.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd: list[str]) -> tuple[int, str]:
    p = subprocess.run([sys.executable, *cmd], cwd=ROOT,
                       capture_output=True, text=True,
                       env={**os.environ, "MLFLOW_DISABLE_AGENT_HINT": "1"})
    return p.returncode, (p.stdout or "") + (p.stderr or "")


DEFAULT_CONNECTOR = ROOT / "agenticAI_with_GPUs" / "compute"


def mirror_workspace(dest: Path, connector: Path, workspace: Path | None) -> None:
    """Copy this machine's side of the run into the run directory.

    Two things live here rather than on the cluster. The connector's ledgers
    (jobs.jsonl, audit.log, the sacct ledger) are written by connector.py as it
    submits and polls. The agent's identity files (run_manifest.json,
    RUN_REPORT.md, external_reads.log) are written into its own workspace.
    record.py reads one directory, so both are mirrored into it.

    `connector` must point at the copy the *agent* is driving, not the one in
    this repo. An agent run gets its own connector copy with empty ledgers
    precisely so its actions are not mixed with an earlier run's, and defaulting
    to the repo's copy would undo that by mirroring somebody else's jobs in.

    Copied, never moved: the originals stay authoritative.
    """
    out = dest / "connector-ledger"
    out.mkdir(parents=True, exist_ok=True)
    for name in ("jobs.jsonl", "audit.log"):
        src = connector / name
        if src.exists():
            (out / name).write_text(src.read_text(encoding="utf-8", errors="replace"),
                                    encoding="utf-8")
    for led in connector.glob("ledger_*.txt"):
        (out / led.name).write_text(led.read_text(encoding="utf-8", errors="replace"),
                                    encoding="utf-8")

    if not workspace:
        return
    # R0 puts these at the root of the agent's workspace. Without them a record
    # has no model, no brief hash and no started_utc, which also means no trace
    # can ever be matched to it.
    for name in ("run_manifest.json", "RUN_REPORT.md", "external_reads.log"):
        src = workspace / name
        if src.exists():
            (dest / name).write_text(src.read_text(encoding="utf-8", errors="replace"),
                                     encoding="utf-8")


def summary(record_path: Path) -> str:
    """One line, so a long watch stays readable."""
    if not record_path.exists():
        return "no record yet"
    rec = json.loads(record_path.read_text(encoding="utf-8"))
    ev = rec.get("events") or {}
    curve = rec.get("curve") or []
    bits = [f"{ev.get('records', 0)} events",
            f"{ev.get('designs') or 0} designs",
            f"{ev.get('scores') or 0} scores"]
    if ev.get("success_designs"):
        bits.append(f"{ev['success_designs']} successful")
    if ev.get("clusters"):
        bits.append(f"{ev['clusters']} clusters")
    # Expect this to be false for most of a live run. Polling a running job
    # pulls half-written files, so a score can arrive before the design record
    # it points at. The last poll after the job ends is the authoritative one;
    # everything before it is a progress indicator, not a result.
    bits.append("traceable" if ev.get("traceable") else
                f"NOT traceable ({ev.get('orphan_scores') or 0} orphan)")
    if curve:
        last = curve[-1]
        bits.append(f"curve {len(curve)}pt "
                    f"raw={last['cum_raw_successes']} "
                    f"uniq={last['cum_unique_successes']} "
                    f"@{last['cum_gpu_hours']}h")
    return "  ".join(bits)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--records", type=Path, default=Path("eval/out/records"))
    ap.add_argument("--workspace", type=Path, default=None,
                    help="the agent's working directory, holding AGENTS_project.md and "
                         "its connector copy. Without it the record has no "
                         "identity and no trace can be matched to the run.")
    ap.add_argument("--connector", type=Path, default=None,
                    help="compute/ dir of the connector the agent is driving "
                         "(default: <workspace>/agenticAI_with_GPUs/compute, "
                         "else this repo's copy)")
    ap.add_argument("--every", type=int, default=30, help="seconds between polls")
    ap.add_argument("--max-polls", type=int, default=0, help="0 = until Ctrl-C")
    args = ap.parse_args()

    if args.connector is None:
        args.connector = (args.workspace / "agenticAI_with_GPUs" / "compute"
                          if args.workspace else DEFAULT_CONNECTOR)
    if not (args.connector / "jobs.jsonl").exists():
        print(f"warning: no jobs.jsonl under {args.connector}", flush=True)
        print("         without a job ledger the record has no jobs to attach "
              "successes to, so the cost curve cannot be built.\n", flush=True)

    record_path = args.records / f"{args.dest.name}.json"
    print(f"watching {args.run_id} every {args.every}s   (Ctrl-C stops watching, not the run)", flush=True)
    print("  ui:  python -m mlflow ui --backend-store-uri sqlite:///eval/out/mlflow.db", flush=True)
    print("  note: 'NOT traceable' is expected while the job runs. A poll pulls", flush=True)
    print("        half-written files; only the poll after the job ends counts.\n", flush=True)

    n = 0
    last = None
    try:
        while True:
            n += 1
            stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")

            # The job ledger is already local, in the connector copy, but
            # record.py reads one run directory. Mirror it in so the curve has
            # jobs to attach successes to; without it there is no x axis.
            mirror_workspace(args.dest, args.connector, args.workspace)

            rc, out = run(["eval/fetch_events.py", "--run-id", args.run_id,
                           "--dest", str(args.dest), "--quiet"])
            if rc == 1:            # nothing there yet; the job may still be queued
                print(f"  {stamp}  waiting for events", flush=True)
            else:
                run(["eval/record.py", str(args.dest), "-o", str(record_path)])
                # --overwrite because the record changes every poll while the
                # run is live; the fingerprint skip is for finished runs.
                run(["eval/mlflow_load.py", str(args.records), "--overwrite"])
                line = summary(record_path)
                if line != last:
                    print(f"  {stamp}  {line}", flush=True)
                    last = line
                else:
                    print(f"  {stamp}  (unchanged)", flush=True)

            if args.max_polls and n >= args.max_polls:
                break
            time.sleep(args.every)
    except KeyboardInterrupt:
        print("\nstopped watching. The run is unaffected.", flush=True)
    print(f"\nrecord: {record_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
