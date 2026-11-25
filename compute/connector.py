#!/usr/bin/env python3
"""Drive a remote compute runner from your laptop.

    python connector.py check                      # config + connectivity
    python connector.py preflight                  # survey the cluster (hpc only)
    python connector.py submit probe_gpu.sbatch    # stage + start, record the run id
    python connector.py status                     # what is queued or ran today
    python connector.py watch <id>                 # poll until it finishes
    python connector.py logs <id>                  # stdout
    python connector.py fetch <id>                 # pull artifacts locally
    python connector.py cancel <id>                # stop it
    python connector.py ledger                     # GPU-hours, cumulative

Runner comes from connector_config.json ("default"), overridable with
--runner. Requires only `ssh` on PATH for the hpc runner; no pip installs.

Nothing is held in process memory: run ids are written to jobs.jsonl at submit
time, so a later invocation recovers state from the runner alone. Every action
is appended to audit.log.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from runners import REGISTRY, Runner, RunnerError

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "connector_config.json"
EXAMPLE = HERE / "connector_config.example.json"


# ------------------------------------------------------------------- config

def load_runner(name: str | None) -> Runner:
    if not CONFIG.exists():
        raise RunnerError(
            f"{CONFIG.name} not found.\n"
            f"  cp {EXAMPLE.name} {CONFIG.name}\n"
            f"  then fill in user and account.")
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RunnerError(f"{CONFIG.name} is not valid JSON: {exc}")

    chosen = name or cfg.get("default")
    if not chosen:
        raise RunnerError(f'{CONFIG.name} has no "default" and no --runner given')
    if chosen not in REGISTRY:
        raise RunnerError(f"unknown runner {chosen!r}; "
                           f"known: {', '.join(REGISTRY)}")

    settings = (cfg.get("runners") or {}).get(chosen)
    if settings is None:
        raise RunnerError(f'{CONFIG.name} has no settings for runner "{chosen}"')

    return REGISTRY[chosen](settings)


def resolve_script(name: str) -> Path:
    p = Path(name)
    return p if p.is_absolute() else (HERE / p)


# ------------------------------------------------------------------ commands

def cmd_check(be: Runner, args) -> int:
    print(f"config : {CONFIG}")
    print(f"runner : {be.name}")
    be.connect()
    print(f"target : {be.describe()}")
    print("\nOK")
    return 0


def cmd_preflight(be: Runner, args) -> int:
    script = HERE / "preflight_login.sh"
    if not script.exists():
        raise RunnerError(f"{script.name} not found")
    if be.name != "hpc":
        raise RunnerError("preflight is Slurm-specific; use --runner hpc")
    be.connect()
    text = script.read_text(encoding="utf-8").replace("\r\n", "\n")
    proc = be._exec(be._ssh_args() + ["bash -s"], text, 600)
    be.audit("preflight", script.name, proc.returncode)
    print(proc.stdout)
    if proc.stderr.strip():
        sys.stderr.write(proc.stderr)
    return proc.returncode


def resolve_run_id(be: Runner, args) -> str:
    """One id for a whole run, not per job.

    Explicit beats remembered beats new. The most recent id is read back from
    `jobs.jsonl` rather than held in memory, because a run routinely outlives
    the session that started it.
    """
    if getattr(args, "run_id", None):
        return args.run_id
    if not getattr(args, "new_run", False):
        for entry in reversed(be.load_runs(be.name)):
            if entry.get("run"):
                return entry["run"]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")


def resolve_profile(args) -> Path | None:
    """The project's rules.json: named, or found from the working directory up.

    Not required. A project that records no scored results needs no profile, and
    the recording module still writes a lifecycle without one.
    """
    if getattr(args, "profile", None):
        p = Path(args.profile)
        if not p.is_file():
            raise RunnerError(f"no profile at {p}")
        return p
    here = Path.cwd().resolve()
    for d in (here, *here.parents):
        candidate = d / "rules.json"
        if candidate.is_file():
            return candidate
    return None


def operator_emit(be: Runner, run_id: str, profile: Path | None = None):
    """`emit`, configured to write this operator's records locally.

    The connector runs on a laptop; the job's own records are written on the
    cluster. Rather than reaching across SSH per record, the operator is simply
    another writer: its file lands under `runs/<run_id>/events/`, and a reader
    merges it with the fetched job events by (utc, seq). That is the same
    one-file-per-writer rule the job side already follows.

    Returns None if the recording module is unavailable, because losing the
    operator's own bookkeeping must never stop a submit.
    """
    local = HERE / "runs" / run_id
    os.environ["RUN_ID"] = run_id
    os.environ["RUN_DIR"] = str(local)
    os.environ["RUN_STAGE"] = "admin"
    os.environ["RUN_JOB_ID"] = f"operator-{run_id}"
    if profile:
        os.environ["EMIT_PROFILE"] = str(profile)
    try:
        sys.path.insert(0, str(HERE))
        import emit
        emit.load_profile(profile)
        return emit
    except Exception as exc:                        # noqa: BLE001
        print(f"  note: not recording operator events ({exc})", file=sys.stderr)
        return None


def cmd_start(be: Runner, args) -> int:
    """Open a run: write `run_started` before any job exists."""
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y-%m-%d-%H%M%S")
    profile = resolve_profile(args)
    em = operator_emit(be, run_id, profile)
    if em is None:
        return 1
    brief = Path(args.brief)
    if not brief.is_file():
        raise RunnerError(f"no brief at {brief}")
    em.write("run_started",
             model=args.model, arm=args.arm, harness=args.harness,
             brief_sha256=em.sha256_file(brief),
             workspace_root=str(Path(args.workspace or ".").resolve()),
             brief_path=str(brief), effort=args.effort,
             gpu_hour_ceiling=args.ceiling)
    be.record_run({"job_id": None, "run": run_id, "event": "run_started",
                   "profile": profile.name if profile else None})
    print(f"run {run_id} started")
    print(f"  events : {HERE / 'runs' / run_id / 'events'}")
    print(f"  profile: {profile.name if profile else 'none'}")
    print(f"  submit : python connector.py submit <script> --run-id {run_id}")
    return 0


def cmd_outcome(be: Runner, args) -> int:
    """Close a run: write `run_ended`, always, including for a run that produced
    nothing. Those runs currently read as empty rows, indistinguishable from a
    parse failure; this makes the ending a recorded fact."""
    em = operator_emit(be, args.run_id, resolve_profile(args))
    if em is None:
        return 1
    em.run_ended(args.outcome, reason=args.reason)
    print(f"run {args.run_id} ended: {args.outcome}")
    return 0


def cmd_submit(be: Runner, args) -> int:
    be.connect()
    script = resolve_script(args.script)
    be.run_id = resolve_run_id(be, args)
    be.profile = resolve_profile(args)
    opts = {k: getattr(args, k) for k in
            ("partition", "gres", "account", "time", "array", "name", "label")}
    run_id = be.submit(script, {k: v for k, v in opts.items() if v})

    em = operator_emit(be, be.run_id, be.profile)
    if em is not None:
        em.write("job_submitted", for_job=run_id, script=script.name,
                 label=args.label or None,
                 partition=args.partition or be.cfg.get("partition"),
                 gres=args.gres or be.cfg.get("gres"),
                 submitted_utc=datetime.now(timezone.utc).isoformat())

    print(f"submitted {run_id}  ({script.name})  runner={be.name}")
    print(f"  run   : {be.run_id}"
          + (f"   profile: {be.profile.name}" if be.profile else "   profile: none"))
    print(f"  watch : python connector.py watch {run_id}")
    print(f"  logs  : python connector.py logs {run_id}")
    return 0


def cmd_status(be: Runner, args) -> int:
    be.connect()
    if be.name != "hpc":
        raise RunnerError("status overview is Slurm-specific so far")
    print("=== queue ===")
    out = be._run('squeue -u $(whoami) -o "%.12i %.14P %.18j %.9T %.11M %.6D %R"',
                  check=False, action="status").stdout.strip()
    print(out if out.count("\n") else out + "\n  (nothing queued or running)")
    print("\n=== finished recently ===")
    out = be._run(f'sacct -u $(whoami) -S {args.since} '
                  '--format=JobID,JobName%20,State,Elapsed,NodeList -P '
                  '| grep -v "\\.batch\\|\\.extern"',
                  check=False, action="status").stdout.strip()
    print(out or "  (none)")
    return 0


def cmd_watch(be: Runner, args) -> int:
    be.connect()
    final = be.watch(args.run_id, interval=args.interval, timeout=args.timeout)
    print(f"\n{args.run_id}: {final}")
    if be.name == "hpc":
        out = be._run(f"sacct -j {args.run_id} "
                      "--format=JobID,State,Elapsed,TotalCPU,MaxRSS,ReqTRES%40 -P | head -3",
                      check=False, action="status").stdout.strip()
        print(out)
    return 0


def cmd_logs(be: Runner, args) -> int:
    be.connect()
    print(be.logs(args.run_id, tail=args.tail))
    return 0


def cmd_fetch(be: Runner, args) -> int:
    be.connect()
    got = be.fetch(args.run_id, Path(args.dest) if args.dest else None)
    if not got:
        print(f"nothing found for {args.run_id}")
        return 1
    for p in got:
        print(f"  {p}")
    return 0


def cmd_cancel(be: Runner, args) -> int:
    be.connect()
    be.cancel(args.run_id)
    print(f"cancelled {args.run_id}")
    return 0


def cmd_ledger(be: Runner, args) -> int:
    """Compute spent, cumulative, in COMPLETION order.

    Completion order matters: charging in score order implies you knew which
    runs would succeed before paying for them, which makes any cost curve
    retrospectively optimistic.
    """
    # jobs.jsonl also holds operator bookkeeping entries (a run_started, say)
    # which carry no job id. Those are not jobs and must not reach sacct.
    runs = [r for r in be.load_runs(be.name) if r.get("job_id")]
    if not runs:
        print(f"no runs recorded for runner {be.name}")
        return 1
    be.connect()
    labels = {r["job_id"]: (r.get("label") or r.get("script", "")) for r in runs}
    run_of = {r["job_id"]: r.get("run") for r in runs}
    rows = be.cost([r["job_id"] for r in runs])
    if not rows:
        print("no cost data returned")
        return 1

    # unfinished runs sort last: they have consumed compute but have no end yet
    rows.sort(key=lambda r: (r["end"] in ("", "Unknown"), r["end"]))

    print(f"{'run':>10}  {'state':<11} {'gpus':>4} {'elapsed':>9} "
          f"{'gpu_hrs':>8} {'cumul':>8}  label")
    total = 0.0
    for r in rows:
        total += r["gpu_hours"]
        print(f"{r['run_id']:>10}  {r['state']:<11} {r['ngpu']:>4} "
              f"{r['elapsed_s']:>8.0f}s {r['gpu_hours']:>8.4f} {total:>8.4f}  "
              f"{labels.get(r['run_id'].split('_')[0], '')}")
    print(f"\ntotal: {total:.4f} GPU-hours across {len(rows)} runs")
    if any(r["ngpu"] == 0 for r in rows):
        print("note: runs showing 0 GPUs requested no gres — CPU time, not GPU time")

    # Record each job's cost, charged to the job itself rather than to this
    # process. Re-running the ledger rewrites these from sacct, so a job whose
    # figures were not yet final gets a later, truer record; readers take the
    # last one for a job.
    def _clean(value: str | None) -> str | None:
        """sacct writes "Unknown" for a time a job never reached."""
        return None if value in (None, "", "Unknown") else value

    written = 0
    for r in rows:
        run_id = run_of.get(r["run_id"].split("_")[0])
        if not run_id:
            continue
        em = operator_emit(be, run_id, resolve_profile(args))
        if em is None:
            break
        try:
            # Every job gets a record, including one cancelled while pending.
            # Such a job has a state but no start or end, and the brief asks for
            # it anyway: an allocation is charged in full, and a curve that omits
            # it is retrospectively optimistic. The times are simply absent --
            # read later as null, not as zero.
            em.write("job_ended", for_job=r["run_id"], state=r["state"],
                     elapsed_s=int(r["elapsed_s"]), gpus=r["ngpu"],
                     gpu_hours=round(r["gpu_hours"], 4),
                     start_utc=_clean(r.get("start")),
                     end_utc=_clean(r.get("end")))
            written += 1
        except Exception as exc:                    # noqa: BLE001
            print(f"  note: {r['run_id']} not recorded ({exc})", file=sys.stderr)
    if written:
        print(f"recorded job_ended for {written} finished job(s)")
    return 0


# --------------------------------------------------------------------- entry

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="connector.py",
                                description="Drive a remote compute runner.")
    p.add_argument("--runner", choices=sorted(REGISTRY),
                   help="override connector_config.json default")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="verify config and connectivity")
    sub.add_parser("preflight", help="survey the cluster (hpc only)")

    s = sub.add_parser("start", help="open a run and record run_started")
    s.add_argument("--run-id", help="defaults to a UTC timestamp")
    s.add_argument("--model", required=True, help="e.g. claude-opus-5")
    s.add_argument("--arm", required=True, help="which experimental arm this run is")
    s.add_argument("--harness", required=True, help="e.g. claude-code-vscode")
    s.add_argument("--brief", required=True, help="path to the project brief; it is hashed")
    s.add_argument("--workspace", help="workspace root (default: here)")
    s.add_argument("--effort", help="reasoning effort, if the harness exposes one")
    s.add_argument("--ceiling", type=float, help="GPU-hour ceiling from the brief")
    s.add_argument("--profile", help="path to rules.json (found automatically if above cwd)")

    s = sub.add_parser("outcome", help="close a run and record run_ended")
    s.add_argument("run_id")
    s.add_argument("outcome", help="completed, partial, refused, quota_exhausted, "
                                   "environment_unavailable, synthetic_substitute, crashed")
    s.add_argument("--reason", help="what was cut, or why it ended that way")
    s.add_argument("--profile")

    s = sub.add_parser("submit", help="stage a job script and start it")
    s.add_argument("script")
    for flag in ("--partition", "--gres", "--account", "--time", "--name"):
        s.add_argument(flag)
    s.add_argument("--array", help="e.g. 0-18%%4 (throttled to 4 at a time)")
    s.add_argument("--label", default="", help="free-text tag recorded in the ledger")
    s.add_argument("--run-id", help="group this job into a run. Reuses the most "
                                    "recent run id if omitted; pass --new-run to start one")
    s.add_argument("--new-run", action="store_true",
                   help="start a new run id instead of joining the most recent")
    s.add_argument("--profile", help="path to the project's rules.json "
                                     "(found automatically if it sits above the working directory)")

    s = sub.add_parser("status", help="queue plus recent history")
    s.add_argument("--since", default="today")

    s = sub.add_parser("watch", help="poll until the run finishes")
    s.add_argument("run_id")
    s.add_argument("--interval", type=int, default=20)
    s.add_argument("--timeout", type=int, default=3600)

    s = sub.add_parser("logs", help="print a run's stdout")
    s.add_argument("run_id")
    s.add_argument("--tail", type=int, default=0, help="last N lines only")

    s = sub.add_parser("fetch", help="copy artifacts locally")
    s.add_argument("run_id")
    s.add_argument("--dest")

    s = sub.add_parser("cancel", help="stop a run")
    s.add_argument("run_id")

    s = sub.add_parser("ledger", help="GPU-hours, cumulative, completion order")
    s.add_argument("--profile")
    return p


def main() -> int:
    args = build_parser().parse_args()
    handlers = {
        "check": cmd_check, "preflight": cmd_preflight, "submit": cmd_submit,
        "status": cmd_status, "watch": cmd_watch, "logs": cmd_logs,
        "fetch": cmd_fetch, "cancel": cmd_cancel, "ledger": cmd_ledger,
        "start": cmd_start, "outcome": cmd_outcome,
    }
    try:
        be = load_runner(args.runner)
        return handlers[args.command](be, args)
    except RunnerError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except KeyboardInterrupt:
        sys.stderr.write("\ninterrupted (the remote run is unaffected)\n")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
