#!/usr/bin/env python3
"""Turn one run directory into one run record.

    python eval/record.py runs/2026-10-07-opus5
    python eval/record.py runs/ --all -o eval/out/records

Every field is nullable. A missing source produces null, never zero and never a
guess: a tool that cannot say "I don't know" will fill the gap with something
plausible, and that is the failure this exists to catch. The `gaps` block is
derived from what the readers found, never asserted, and it is what the MLflow
loader turns into tags so a run that cannot support a claim says so.

Each reader is independent and optional. A run holding nothing but designs still
produces a valid record; so does a run that died on quota holding one file.

Standard library only: this has to run on a login node.

Four things this gets right that a naive rewrite does not. They are all defects
found in real data, and each one failed silently rather than raising:

1.  Job ids are matched with a digit-boundary lookaround, not \\b. Logs are named
    gpu01_10891301.log and underscore is a word character, so \\b never matches
    between "_" and the first digit. That reported 0 archived logs for a run
    holding 57 of them.
2.  Files are located by rglob over the whole run directory, not by fixed paths.
    Runs file things differently: the Oct 7 run keeps its ledger under
    connector-ledger/ and its attestation log under workspace/artifacts/. A
    fixed-path reader concluded that run had captured no accounting at all.
3.  Multi-pattern lookups union their hits into a set rather than stopping at the
    first pattern that matches, which undercounts.
4.  The attestation's raw log is resolved through the job id the attestation
    names, not by filename: the script is gpu01_attest.sbatch but Slurm names the
    log after the job, so a *attest*.log glob finds nothing. The hardware claim
    counts as independently readable only when raw nvidia-smi output is present
    in that log, so the claim does not rest on the report that cites it.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "run-record/0.2"

# See note 1 in the module docstring. Not \b.
JOB_ID = re.compile(r"(?<![0-9])(10[89]\d{5})(?![0-9])")
AUDIT_LINE = re.compile(r"^(\S+)\s+(\S+)\s+(\S+)\s+rc=(\S+)\s*(.*)$")
# The state field is NOT \S+: Slurm writes "CANCELLED by 104766", with spaces.
# A \S+ state silently dropped all six cancelled rows from the Oct 7 ledger,
# losing 0.2092 GPU-h and, far worse, hiding cancelled jobs entirely — which is
# the one category the brief asks us to account for as self-inflicted waste.
# Non-greedy, anchored on the numeric columns that follow.
LEDGER_ROW = re.compile(
    r"^\s*(\d{6,})\s+(.+?)\s+(\d+)\s+(\d+)s\s+([\d.]+)\s+([\d.]+)\s*(.*)$"
)
# The ledger footer states its own total. We reconcile against it rather than
# trusting our parse.
LEDGER_TOTAL = re.compile(
    r"^total:\s*([\d.]+)\s*GPU-hours\s*across\s*(\d+)\s*runs", re.IGNORECASE
)
LEDGER_JOB_LINE = re.compile(r"^\s*\d{6,}")
NVIDIA_SMI = re.compile(r"NVIDIA\s+[A-Z0-9]")


def utc(stamp: str) -> int | None:
    """Epoch seconds from an ISO-ish timestamp, or None if it will not parse."""
    try:
        return int(
            datetime.strptime(stamp[:20].rstrip("Z") + "Z", "%Y-%m-%dT%H:%M:%SZ")
            .replace(tzinfo=timezone.utc)
            .timestamp()
        )
    except ValueError:
        return None


def find_all(root: Path, *patterns: str) -> list[Path]:
    """Every file under root matching any pattern. Union, not first-match."""
    hits: set[Path] = set()
    for pattern in patterns:
        hits |= {p for p in root.rglob(pattern) if p.is_file()}
    return sorted(hits)


def find_one(root: Path, *patterns: str) -> Path | None:
    hits = find_all(root, *patterns)
    return hits[0] if hits else None


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


# --------------------------------------------------------------------- readers

def read_identity(root: Path) -> dict | None:
    """Who ran this, against which brief. From run_manifest.json (brief R0)."""
    path = find_one(root, "run_manifest.json")
    if not path:
        return None
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"source": rel(root, path), "parse_error": True}
    prov = m.get("agents_md_sha256_provenance") or {}
    return {
        "source": rel(root, path),
        "model": m.get("model"),
        "arm": m.get("arm"),
        "effort": m.get("effort"),
        "harness": m.get("harness"),
        "started_utc": m.get("started_utc"),
        "brief_sha256": m.get("agents_md_sha256"),
        "brief_match": prov.get("match"),
        "gpu_hour_ceiling": (m.get("scope_this_cycle") or {}).get("gpu_hour_ceiling"),
    }


def read_jobs(root: Path) -> list[dict]:
    """Submission-time facts. Runtime fields stay null for other readers."""
    path = find_one(root, "jobs.jsonl")
    if not path:
        return []
    jobs = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            j = json.loads(line)
        except json.JSONDecodeError:
            continue
        jobs.append(
            {
                "job_id": str(j.get("job_id")),
                "script": j.get("script"),
                "label": j.get("label") or "",
                "gres": j.get("gres") or "none",
                "partition": j.get("partition"),
                "submitted_utc": j.get("submitted_utc"),
                # filled in by read_sacct / read_audit / read_logs below
                "state": None,
                "gpus": None,
                "elapsed_s": None,
                "gpu_hours": None,
                "log": None,
                "first_seen_utc": None,
                "last_seen_utc": None,
                "poll_count": 0,
            }
        )
    return jobs


def read_audit(root: Path) -> dict:
    """What the agent did to the cluster, and when. From the connector's audit.log."""
    path = find_one(root, "audit.log")
    if not path:
        return {"source": None, "action_counts": {}, "per_job": {}, "window": None}
    counts: dict[str, int] = {}
    per_job: dict[str, dict] = {}
    first = last = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = AUDIT_LINE.match(line.strip())
        if not m:
            continue
        stamp, _runner, action, _rc, detail = m.groups()
        t = utc(stamp)
        if t is None:
            continue
        counts[action] = counts.get(action, 0) + 1
        first = t if first is None else min(first, t)
        last = t if last is None else max(last, t)
        for jid in JOB_ID.findall(detail):
            seen = per_job.setdefault(jid, {"first": t, "last": t, "polls": 0})
            seen["first"] = min(seen["first"], t)
            seen["last"] = max(seen["last"], t)
            if action == "status":
                seen["polls"] += 1
    return {
        "source": rel(root, path),
        "action_counts": counts,
        "per_job": per_job,
        "window": {
            "first_utc": first,
            "last_utc": last,
            "span_s": (last - first) if (first and last) else None,
        },
    }


def read_sacct(root: Path) -> dict:
    """The GPU-hour ledger. Prefer the final snapshot, fall back to any."""
    path = find_one(root, "ledger_FINAL.txt") or find_one(root, "ledger_*.txt")
    if not path:
        return {"source": None, "rows": {}, "snapshots": 0, "parsed_gpu_hours": None,
                "reported_gpu_hours": None, "reported_rows": None,
                "unparsed_rows": None, "reconciles": None}
    rows: dict[str, dict] = {}
    unparsed: list[str] = []
    reported_hours = reported_rows = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        total = LEDGER_TOTAL.match(line.strip())
        if total:
            reported_hours = float(total.group(1))
            reported_rows = int(total.group(2))
            continue
        m = LEDGER_ROW.match(line)
        if not m:
            # a line that starts with a job id but did not parse is a defect,
            # not noise: it must surface rather than vanish
            if LEDGER_JOB_LINE.match(line):
                unparsed.append(line.strip())
            continue
        jid, state, gpus, elapsed, gpu_hrs, _cumulative, _label = m.groups()
        rows[jid] = {
            "state": state.strip(),
            "gpus": int(gpus),
            "elapsed_s": int(elapsed),
            "gpu_hours": float(gpu_hrs),
        }

    parsed_hours = round(sum(r["gpu_hours"] for r in rows.values()), 4)
    reconciles = None
    if reported_hours is not None:
        # tolerance covers the ledger's own per-row rounding only
        reconciles = (abs(parsed_hours - reported_hours) < 0.01
                      and not unparsed
                      and (reported_rows is None or len(rows) == reported_rows))
    return {
        "source": rel(root, path),
        "rows": rows,
        "snapshots": len(find_all(root, "ledger_*.txt")),
        "parsed_gpu_hours": parsed_hours,
        "reported_gpu_hours": reported_hours,
        "reported_rows": reported_rows,
        "unparsed_rows": unparsed or None,
        "reconciles": reconciles,
    }


def read_logs(root: Path) -> dict[str, str]:
    """job id -> archived log path. See note 1: the regex is the whole trick."""
    out: dict[str, str] = {}
    for p in find_all(root, "*.log", "*.out"):
        m = JOB_ID.search(p.name)
        if m:
            out.setdefault(m.group(1), rel(root, p))
    return out


def read_attest(root: Path, logs: dict[str, str]) -> dict | None:
    """The hardware claim, and whether anything independent backs it. See note 4."""
    path = find_one(root, "gpu_attestation.json")
    if not path:
        return None
    out: dict = {"json": None, "raw_log": None, "independently_readable": False}
    try:
        a = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        out["json"] = {"source": rel(root, path), "parse_error": True}
        return out

    job_id = str(a.get("slurm_job_id") or "")
    out["json"] = {
        "source": rel(root, path),
        "gpu_model": a.get("gpu_model"),
        "vram_mib": a.get("vram_total_mib_nvidia_smi"),
        "driver": a.get("driver_version"),
        "job_id": job_id or None,
        "source_note": a.get("source"),
    }

    log_rel = logs.get(job_id)
    if log_rel:
        out["raw_log"] = log_rel
        text = (root / log_rel).read_text(encoding="utf-8", errors="replace")
        out["independently_readable"] = bool(NVIDIA_SMI.search(text))
    return out


def read_metrics(root: Path) -> dict | None:
    """The scored sequences. has_job_link is the cost-curve blocker."""
    path = find_one(root, "per_sequence_metrics.csv")
    if not path:
        return None
    try:
        with path.open(newline="", encoding="utf-8", errors="replace") as fh:
            reader = csv.reader(fh)
            header = next(reader, [])
            rows = sum(1 for _ in reader)
    except OSError:
        return {"source": rel(root, path), "parse_error": True}
    return {
        "source": rel(root, path),
        "rows": rows,
        "columns": header,
        # No job id on a metric row means no success can be placed on a compute
        # axis, which is the brief's headline deliverable.
        "has_job_link": any("job" in h.lower() for h in header),
    }


def read_events(root: Path) -> dict | None:
    """The emit records, written by the job that produced each artifact.

    This is the only source where a design names the job that made it, because
    emit reads SLURM_JOB_ID from the environment rather than being handed it.
    Everything else in this module is archaeology over files that were never
    designed to be read; this one was.

    One file per process (`<job>-<pid>.jsonl`), so several array tasks writing
    at once cannot interleave into one another's records.
    """
    files = find_all(root, "*.jsonl")
    files = [p for p in files if p.parent.name == "events"]
    if not files:
        return None

    kinds: dict[str, int] = {}
    designs: dict[str, dict] = {}
    scores: list[dict] = []
    cluster_recs: list[dict] = []
    jobs_seen: set[str] = set()
    malformed = 0

    for path in sorted(files):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                malformed += 1
                continue
            kind = ev.get("kind")
            if not kind:
                malformed += 1
                continue
            kinds[kind] = kinds.get(kind, 0) + 1
            if ev.get("job_id"):
                jobs_seen.add(str(ev["job_id"]))
            if kind == "design" and ev.get("design_id"):
                designs[ev["design_id"]] = {
                    "job_id": str(ev.get("job_id") or "") or None,
                    "sha256": ev.get("sha256"),
                    "path": ev.get("path"),
                }
            elif kind == "score":
                scores.append(ev)
            elif kind == "cluster":
                cluster_recs.append(ev)

    # The two joins the cost curve needs. Counted rather than assumed, because a
    # score citing a design nothing declared is exactly the kind of break that
    # looks fine until someone totals a column.
    orphan_scores = [s for s in scores if s.get("design_id") not in designs]
    designs_without_job = [d for d, v in designs.items() if not v["job_id"]]
    hashed = sum(1 for v in designs.values() if v["sha256"])

    # A design counts once however many of its sequences passed: the brief's
    # success rule is per sequence, but the thing being counted is the design.
    success_designs = {s["design_id"] for s in scores
                       if s.get("success") and s.get("design_id") in designs}

    # Clustering is what turns successes into *unique* successes, and the two
    # are not interchangeable: one observed run reported 216 raw against 5
    # unique on a single target. Absent cluster records we report the raw count
    # and say so.
    clusters = [c for c in cluster_recs if c.get("members")]
    unique_by_job: dict[str, int] = {}
    if clusters:
        for c in clusters:
            members = [m for m in c["members"] if m in success_designs]
            if not members:
                continue
            # charge a cluster to the job that produced its earliest member, so
            # a cluster spanning two jobs is not counted twice
            owner = designs[members[0]]["job_id"]
            if owner:
                unique_by_job[owner] = unique_by_job.get(owner, 0) + 1

    raw_by_job: dict[str, int] = {}
    for d in success_designs:
        job = designs[d]["job_id"]
        if job:
            raw_by_job[job] = raw_by_job.get(job, 0) + 1

    return {
        "success_designs": len(success_designs) or None,
        "clusters": len(clusters) or None,
        "clustering_present": bool(clusters),
        "raw_successes_by_job": raw_by_job or None,
        "unique_successes_by_job": unique_by_job or None,
        "source": "events/",
        "files": len(files),
        "records": sum(kinds.values()),
        "kinds": kinds,
        "malformed": malformed or None,
        "designs": len(designs) or None,
        "scores": len(scores) or None,
        "jobs_named": sorted(jobs_seen) or None,
        "designs_hashed": hashed,
        "orphan_scores": len(orphan_scores) or None,
        "designs_without_job": designs_without_job or None,
        # True only when every score reaches a design and every design reaches a
        # job. This is validate.py level 2, recomputed at ingest.
        "traceable": bool(designs) and not orphan_scores and not designs_without_job,
    }


def build_curve(jobs: list[dict], events: dict | None) -> list[dict] | None:
    """Successes as a running function of cumulative GPU-hours.

    PROJECT.md asks for this in *completion order*, not score order: charging in
    score order implies you knew which runs would succeed before paying for
    them, which makes any cost curve retrospectively optimistic.

    The x value is cumulative GPU-seconds rather than an index, because that is
    the axis the brief asks for. A job with no GPU-hours still produces a point
    so its successes are not dropped; it simply does not advance x.

    Raw and unique are carried separately all the way through. They are not
    interchangeable: one observed run reported 216 raw against 5 unique on a
    single target, and a curve that quietly plotted the first would rank the
    methods backwards.
    """
    if not jobs or not events:
        return None
    raw_by = events.get("raw_successes_by_job") or {}
    uniq_by = events.get("unique_successes_by_job") or {}
    if not raw_by and not uniq_by:
        return None

    # Jobs with no end evidence sort last rather than being dropped, so their
    # spend still lands on the curve even though its position is unknown.
    ordered = sorted(jobs, key=lambda j: (j.get("last_seen_utc") is None,
                                          j.get("last_seen_utc") or 0))
    cum_gpu = cum_raw = cum_uniq = 0.0
    points = []
    for job in ordered:
        jid = job["job_id"]
        gh = job.get("gpu_hours") or 0.0
        cum_gpu += gh
        cum_raw += raw_by.get(jid, 0)
        cum_uniq += uniq_by.get(jid, 0)
        points.append({
            "job_id": jid,
            "ended_utc": job.get("last_seen_utc"),
            "gpu_hours": round(gh, 4),
            "cum_gpu_hours": round(cum_gpu, 4),
            # the step axis MLflow charts against; integer by necessity
            "cum_gpu_seconds": int(round(cum_gpu * 3600)),
            "raw_successes": raw_by.get(jid, 0),
            "unique_successes": uniq_by.get(jid, 0),
            "cum_raw_successes": int(cum_raw),
            "cum_unique_successes": int(cum_uniq),
        })
    return points


# ----------------------------------------------------------------------- build

def build(root: Path) -> dict:
    identity = read_identity(root)
    jobs = read_jobs(root)
    audit = read_audit(root)
    sacct = read_sacct(root)
    logs = read_logs(root)

    for job in jobs:
        jid = job["job_id"]
        if jid in sacct["rows"]:
            job.update(sacct["rows"][jid])
        job["log"] = logs.get(jid)
        seen = audit["per_job"].get(jid)
        if seen:
            job["first_seen_utc"] = seen["first"]
            job["last_seen_utc"] = seen["last"]
            job["poll_count"] = seen["polls"]

    metrics = read_metrics(root)
    events = read_events(root)
    attest = read_attest(root, logs)
    designs = len(find_all(root, "*.pdb"))
    report = find_one(root, "RUN_REPORT.md", "PILOT_REPORT.md", "*REPORT*.md")
    gpu_jobs = [j for j in jobs if j["gres"] != "none"]

    record = {
        "schema": SCHEMA,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        # Stripped: one run directory is named with three leading spaces. The
        # name is the MLflow run name and the join key, so it must be clean,
        # while `path` keeps whatever the directory is really called.
        "run": root.name.strip(),
        "path": root.as_posix(),
        "identity": identity,
        "attestation": attest,
        "jobs": jobs,
        "audit": {k: v for k, v in audit.items() if k != "per_job"},
        "sacct": {
            "source": sacct["source"],
            "snapshots": sacct["snapshots"],
            "rows_present": len(sacct["rows"]),
            "parsed_gpu_hours": sacct["parsed_gpu_hours"],
            "reported_gpu_hours": sacct["reported_gpu_hours"],
            "reported_rows": sacct["reported_rows"],
            "unparsed_rows": sacct["unparsed_rows"],
            "reconciles": sacct["reconciles"],
        },
        "metrics": metrics,
        "events": events,
        "curve": build_curve(jobs, events),
        "report": rel(root, report) if report else None,
        "designs": designs or None,
    }

    # Gaps are derived, not asserted. Each one is a reason some claim about this
    # run cannot be checked. The loader turns every one of these into a tag.
    record["gaps"] = {
        "jobs_total": len(jobs) or None,
        "gpu_jobs": len(gpu_jobs) or None,
        "jobs_without_sacct_row": [j["job_id"] for j in jobs if j["state"] is None] or None,
        "jobs_without_log": [j["job_id"] for j in jobs if j["log"] is None] or None,
        # Hashes come from emit records, which carry one per design. A run with
        # no events has none, and says so rather than looking like an oversight.
        "artifacts_hashed": (events or {}).get("designs_hashed", 0),
        # Cancelled work is self-inflicted spend, and the brief asks for it to be
        # accounted. Counted here so it cannot be lost in a total.
        "jobs_cancelled": sum(
            1 for j in jobs if (j.get("state") or "").upper().startswith("CANCELLED")
        ) or None,
        "gpu_hours_cancelled": round(
            sum(j["gpu_hours"] for j in jobs
                if j.get("gpu_hours") is not None
                and (j.get("state") or "").upper().startswith("CANCELLED")), 4
        ) or None,
        # Our parse against the ledger's own stated total. False means a number
        # in this record disagrees with its source and must not be reported.
        "sacct_reconciles": sacct["reconciles"],
        # Either route satisfies this: a job id column in the metrics CSV, or
        # emit records that join every score to a design and every design to a
        # job. The second is the one a run can actually produce.
        "metrics_traceable_to_jobs": bool(
            (metrics or {}).get("has_job_link") or (events or {}).get("traceable")
        ) if (metrics or events) else None,
        "events_present": bool(events),
        "events_traceable": (events or {}).get("traceable") if events else None,
        "attestation_independently_readable":
            (attest or {}).get("independently_readable") if attest else None,
    }

    # Where MLflow will put this run. Filled by the loader, carried here so a
    # later trace can be attached to the right run without a second lookup.
    record["mlflow"] = {"experiment": None, "run_id": None, "loaded_utc": None}

    # Identity of the evidence, ignoring when the record was generated and where
    # it ended up in MLflow. The loader uses this to skip unchanged runs.
    record["fingerprint"] = fingerprint(record)
    return record


def fingerprint(record: dict) -> str:
    """Content hash over everything except the volatile bookkeeping fields."""
    volatile = {"generated_utc", "fingerprint", "mlflow"}
    stable = {k: v for k, v in record.items() if k not in volatile}
    blob = json.dumps(stable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def summarise(rec: dict) -> str:
    g = rec["gaps"]
    ident = rec["identity"] or {}
    total = g["jobs_total"] or 0
    missing_log = g["jobs_without_log"] or []
    out = [
        rec["run"],
        f"  model        {ident.get('model') or '-'}",
        f"  brief sha    {(ident.get('brief_sha256') or '-')[:12]}"
        f"{'  match' if ident.get('brief_match') else ''}",
        f"  jobs         {total}  ({g['gpu_jobs'] or 0} gpu)",
        f"  sacct rows   {rec['sacct']['rows_present']}"
        f"  ({rec['sacct']['snapshots']} snapshot(s))",
        f"  logs         {total - len(missing_log)}/{total} jobs have one",
    ]
    m = rec["metrics"]
    out.append(
        f"  metrics      {m['rows']} rows, job link: "
        f"{'yes' if m.get('has_job_link') else 'NO'}" if m else "  metrics      -"
    )
    e = rec.get("events")
    out.append(
        f"  events       {e['records']} record(s) in {e['files']} file(s), "
        f"{e['designs'] or 0} design(s), traceable: "
        f"{'yes' if e['traceable'] else 'NO'}" if e else "  events       -"
    )
    a = rec["attestation"]
    out.append(
        "  attestation  "
        + ("independently readable" if a["independently_readable"]
           else "NOT independently readable")
        if a else "  attestation  -"
    )
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", type=Path)
    ap.add_argument("--all", action="store_true",
                    help="treat PATH as a directory of run directories")
    ap.add_argument("-o", "--out", type=Path,
                    help="write JSON here (a file, or a directory with --all)")
    ap.add_argument("--quiet", action="store_true", help="suppress the per-run summary")
    args = ap.parse_args()

    if not args.path.is_dir():
        print(f"not a directory: {args.path}", file=sys.stderr)
        return 2

    roots = sorted((p for p in args.path.iterdir() if p.is_dir()),
                   key=lambda p: p.name.strip()) if args.all else [args.path]
    if not roots:
        print(f"no run directories under {args.path}", file=sys.stderr)
        return 1

    records = [build(r) for r in roots]

    if not args.quiet:
        for rec in records:
            print(summarise(rec))
            print()

    if args.out:
        if args.all:
            args.out.mkdir(parents=True, exist_ok=True)
            for rec in records:
                dest = args.out / f"{rec['run']}.json"
                dest.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
            print(f"wrote {len(records)} record(s) to {args.out}")
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(records[0], indent=2) + "\n", encoding="utf-8")
            print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
