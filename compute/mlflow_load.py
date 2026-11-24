#!/usr/bin/env python3
"""Load run records into MLflow: the results plane of the §5.1 framework.

    python eval/record.py runs/ --all -o eval/out/records
    python eval/mlflow_load.py eval/out/records
    mlflow ui --backend-store-uri sqlite:///eval/out/mlflow.db

One MLflow run per project run, one nested run per Slurm job. Params come from
identity, metrics from the sacct ledger and the metrics CSV, and **every gap is
logged as a tag**, so a run that cannot support a claim says so in the UI rather
than looking merely empty. Most of the runs on disk are sparse; the tags are
what distinguishes "this was not measured" from "this measured zero".

Nothing is invented. Where a record holds null, nothing is logged, and a
`has_<thing>` tag records the absence explicitly.

The tracking URI is a flag, not a constant. SQLite is a testing choice: MLflow 3
put the filesystem store into maintenance mode, so `file:` is not an option, and
nothing downstream may assume a local database.

After a successful load the MLflow run id is written back into the record JSON.
That is the attachment point for the trace plane: a span carrying `run_id` lands
on the run holding that run's params and GPU-hour ledger, which is the join the
framework exists to make.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

try:
    import mlflow
    from mlflow.tracking import MlflowClient
except ImportError:
    print("mlflow is not installed:  pip install mlflow",
          file=sys.stderr)
    raise SystemExit(2)

# Where the store lives and what the experiment is called belong to the project,
# not to this loader. Overridden by environment or by the CLI flags below; the
# fallbacks are deliberately generic, so a project that sets nothing gets a
# local store rather than another project's.
DEFAULT_URI = os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///out/mlflow.db")
DEFAULT_ARTIFACTS = os.environ.get("MLFLOW_ARTIFACT_ROOT", "out/mlartifacts")
DEFAULT_EXPERIMENT = os.environ.get("MLFLOW_EXPERIMENT_NAME", "agentic-runs")

# Tag carrying the record fingerprint, so an unchanged record is skipped rather
# than loaded a second time under the same name.
FINGERPRINT_TAG = "record_fingerprint"


def _fmt_missing(missing: list | None, total: int | None) -> str:
    """"14/68", or "0/68", or "-" when the total itself is unknown."""
    if not total:
        return "-"
    return f"{len(missing or [])}/{total}"


def _tri(value) -> str:
    """Three-valued: a gap that was never measured is not the same as False."""
    return "unknown" if value is None else str(bool(value)).lower()


def completion_order(jobs: list[dict]) -> list[dict]:
    """Jobs ordered by when they finished, as far as the evidence allows.

    COMPUTE_ACCOUNTING requires the GPU-hour total in completion order: charging
    in score order implies you knew which runs would succeed before paying for
    them. Jobs with no end evidence sort last rather than being dropped.
    """
    def key(j):
        end = j.get("last_seen_utc")
        if end is None:
            return (1, 0)
        return (0, end)
    return sorted(jobs, key=key)


def log_record(rec: dict, nest_jobs: bool) -> str:
    ident = rec.get("identity") or {}
    gaps = rec.get("gaps") or {}
    metrics = rec.get("metrics") or {}
    events = rec.get("events") or {}
    attest = rec.get("attestation") or {}
    audit = rec.get("audit") or {}
    sacct = rec.get("sacct") or {}
    jobs = rec.get("jobs") or []

    with mlflow.start_run(run_name=rec["run"]) as parent:
        # ---- params: what the run was, only where the record actually knows
        params = {
            "model": ident.get("model"),
            "arm": ident.get("arm"),
            "effort": ident.get("effort"),
            "harness": ident.get("harness"),
            "brief_sha256": ident.get("brief_sha256"),
            "gpu_hour_ceiling": ident.get("gpu_hour_ceiling"),
            "started_utc": ident.get("started_utc"),
            "gpu_model": (attest.get("json") or {}).get("gpu_model"),
            "driver": (attest.get("json") or {}).get("driver"),
        }
        mlflow.log_params({k: v for k, v in params.items() if v is not None})

        # ---- metrics: measured quantities only
        ordered = completion_order(jobs)
        gpu_hours = sum(j["gpu_hours"] for j in ordered if j.get("gpu_hours") is not None)
        measured = {
            "jobs_total": gaps.get("jobs_total"),
            "gpu_jobs": gaps.get("gpu_jobs"),
            "gpu_hours_charged": round(gpu_hours, 4) if gpu_hours else None,
            "sacct_rows": sacct.get("rows_present"),
            # self-inflicted spend, kept separate so it cannot hide in the total
            "jobs_cancelled": gaps.get("jobs_cancelled"),
            "gpu_hours_cancelled": gaps.get("gpu_hours_cancelled"),
            "scored_sequences": metrics.get("rows"),
            "designs": rec.get("designs"),
            # From emit records. Separate from `designs` above, which counts
            # .pdb files found on disk: a design the job declared and a file
            # someone left lying around are not the same claim.
            "designs_declared": events.get("designs"),
            "designs_hashed": events.get("designs_hashed"),
            "scores_declared": events.get("scores"),
            "event_records": events.get("records"),
            "audit_actions": sum((audit.get("action_counts") or {}).values()) or None,
            "wallclock_s": (audit.get("window") or {}).get("span_s"),
        }
        mlflow.log_metrics({k: v for k, v in measured.items() if v is not None})

        # ---- the cost curve, in completion order and nowhere else
        #
        # The brief asks for successes as a running function of cumulative
        # GPU-hours, so GPU-seconds is the step axis. Charting against a job
        # index instead would answer a different question: spend per job rather
        # than yield per unit of spend.
        curve = rec.get("curve")
        if curve:
            for p in curve:
                x = p["cum_gpu_seconds"]
                mlflow.log_metric("gpu_hours_cumulative", p["cum_gpu_hours"], step=x)
                mlflow.log_metric("raw_successes_cumulative", p["cum_raw_successes"], step=x)
                # Only when cluster records exist. Plotting raw counts under a
                # name that says "unique" is how beam search ends up looking
                # like the best method instead of close to the worst.
                if events.get("clustering_present"):
                    mlflow.log_metric("unique_successes_cumulative",
                                      p["cum_unique_successes"], step=x)
        else:
            # no emit records: spend is still chartable, yield is not
            running = 0.0
            for step, job in enumerate(ordered):
                if job.get("gpu_hours") is None:
                    continue
                running += job["gpu_hours"]
                mlflow.log_metric("gpu_hours_cumulative", round(running, 4), step=step)

        # ---- tags: this is the evidence-discipline surface
        tags = {
            "record_schema": rec.get("schema"),
            FINGERPRINT_TAG: rec.get("fingerprint"),
            "run_path": rec.get("path"),
            "has_identity": _tri(bool(rec.get("identity"))),
            "has_job_ledger": _tri(bool(jobs)),
            "has_sacct": _tri(bool(sacct.get("source"))),
            "has_audit": _tri(bool(audit.get("source"))),
            "has_metrics": _tri(bool(rec.get("metrics"))),
            "has_report": _tri(bool(rec.get("report"))),
            "has_attestation": _tri(bool(rec.get("attestation"))),
            "brief_hash_matches": _tri(ident.get("brief_match")),
            "attestation_independently_readable":
                _tri(gaps.get("attestation_independently_readable")),
            "metrics_traceable_to_jobs": _tri(gaps.get("metrics_traceable_to_jobs")),
            # The emission side. events_traceable is validate.py level 2
            # recomputed at ingest: every score reaches a design, every design
            # reaches a job. A break shows up here rather than only in a
            # validator someone has to remember to run.
            "has_events": _tri(bool(rec.get("events"))),
            "events_traceable": _tri(gaps.get("events_traceable")),
            "events_orphan_scores": (str(events["orphan_scores"])
                                     if events.get("orphan_scores") else None),
            "events_designs_without_job": (str(len(events["designs_without_job"]))
                                           if events.get("designs_without_job") else None),
            "events_jobs_named": (" ".join(events["jobs_named"])[:480]
                                  if events.get("jobs_named") else None),
            # Without cluster records the curve is raw counts, and the brief's
            # headline figure is the clustered one. Say which is on the chart.
            "clustering_present": _tri(events.get("clustering_present"))
                                  if rec.get("events") else None,
            "curve_points": str(len(rec["curve"])) if rec.get("curve") else None,
            "curve_axis": "cum_gpu_seconds" if rec.get("curve") else None,
            # our parse vs the ledger's own stated total. "false" means a number
            # on this run disagrees with its source and must not be reported.
            "sacct_reconciles": _tri(gaps.get("sacct_reconciles")),
            "jobs_missing_log": _fmt_missing(gaps.get("jobs_without_log"),
                                             gaps.get("jobs_total")),
            "jobs_missing_sacct": _fmt_missing(gaps.get("jobs_without_sacct_row"),
                                               gaps.get("jobs_total")),
            "artifacts_hashed": str(gaps.get("artifacts_hashed")),
        }
        mlflow.set_tags({k: v for k, v in tags.items() if v is not None})

        # the record itself, so the UI row can always be traced to its evidence
        mlflow.log_dict(rec, "run_record.json")

        if nest_jobs:
            for job in ordered:
                log_job(job)

        return parent.info.run_id


def log_job(job: dict) -> None:
    with mlflow.start_run(run_name=job["job_id"], nested=True):
        params = {
            "script": job.get("script"),
            "gres": job.get("gres"),
            "partition": job.get("partition"),
            "submitted_utc": job.get("submitted_utc"),
        }
        mlflow.log_params({k: v for k, v in params.items() if v is not None})
        measured = {
            "elapsed_s": job.get("elapsed_s"),
            "gpu_hours": job.get("gpu_hours"),
            "gpus": job.get("gpus"),
            "poll_count": job.get("poll_count"),
        }
        mlflow.log_metrics({k: v for k, v in measured.items() if v is not None})
        mlflow.set_tags({
            "state": job.get("state") or "unknown",
            "has_log": _tri(bool(job.get("log"))),
            "label": (job.get("label") or "")[:250],
        })


def existing_runs(client: MlflowClient, experiment_id: str) -> dict[str, dict]:
    """run_name -> {run_id, fingerprint, children} for top-level runs in the store."""
    all_runs = client.search_runs([experiment_id], max_results=50_000)
    children: dict[str, list[str]] = {}
    for run in all_runs:
        parent = run.data.tags.get("mlflow.parentRunId")
        if parent:
            children.setdefault(parent, []).append(run.info.run_id)

    out: dict[str, dict] = {}
    for run in all_runs:
        if run.data.tags.get("mlflow.parentRunId"):
            continue
        name = run.data.tags.get("mlflow.runName")
        if not name:
            continue
        out[name] = {
            "run_id": run.info.run_id,
            "fingerprint": run.data.tags.get(FINGERPRINT_TAG),
            "children": children.get(run.info.run_id, []),
        }
    return out


def delete_run(client: MlflowClient, entry: dict) -> None:
    """Remove a stale run and its nested job runs.

    Without this, reloading a corrected record leaves two runs with the same
    name in the UI and no way to tell which one is current.
    """
    for child in entry["children"]:
        client.delete_run(child)
    client.delete_run(entry["run_id"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("records", type=Path, help="directory of run record JSON files")
    ap.add_argument("--tracking-uri", default=DEFAULT_URI,
                    help=f"MLflow tracking URI (default {DEFAULT_URI}; local is a "
                         "testing choice, not a commitment)")
    ap.add_argument("--artifacts", default=DEFAULT_ARTIFACTS,
                    help=f"artifact root for a new experiment (default {DEFAULT_ARTIFACTS})")
    ap.add_argument("--experiment", default=DEFAULT_EXPERIMENT)
    ap.add_argument("--no-nest", action="store_true",
                    help="skip the per-job nested runs")
    ap.add_argument("--overwrite", action="store_true",
                    help="reload runs whose record is unchanged (default: skip them)")
    args = ap.parse_args()

    if not args.records.is_dir():
        print(f"not a directory: {args.records}", file=sys.stderr)
        return 2
    paths = sorted(args.records.glob("*.json"))
    if not paths:
        print(f"no records in {args.records}  (run eval/record.py first)", file=sys.stderr)
        return 1

    mlflow.set_tracking_uri(args.tracking_uri)
    client = MlflowClient()
    exp = client.get_experiment_by_name(args.experiment)
    if exp is None:
        exp_id = client.create_experiment(
            args.experiment, artifact_location=Path(args.artifacts).absolute().as_uri()
        )
    else:
        exp_id = exp.experiment_id
    mlflow.set_experiment(experiment_id=exp_id)

    known = existing_runs(client, exp_id)

    loaded = skipped = replaced = 0
    for path in paths:
        rec = json.loads(path.read_text(encoding="utf-8"))
        name = rec["run"]
        prior = known.get(name)

        if prior and not args.overwrite and prior["fingerprint"] == rec.get("fingerprint"):
            print(f"  skip  {name}  (unchanged)")
            skipped += 1
            # keep the record's attachment point pointing at the live run
            if (rec.get("mlflow") or {}).get("run_id") != prior["run_id"]:
                rec["mlflow"] = {"experiment": args.experiment,
                                 "run_id": prior["run_id"],
                                 "tracking_uri": args.tracking_uri}
                path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
            continue

        if prior:
            delete_run(client, prior)
            replaced += 1

        run_id = log_record(rec, nest_jobs=not args.no_nest)

        # write the attachment point back into the record
        rec["mlflow"] = {
            "experiment": args.experiment,
            "run_id": run_id,
            "tracking_uri": args.tracking_uri,
        }
        path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        print(f"  load  {name}  -> {run_id}")
        loaded += 1

    print(f"\n{loaded} loaded ({replaced} replacing a stale run), {skipped} skipped  "
          f"[experiment {args.experiment!r} at {args.tracking_uri}]")
    print(f"mlflow ui --backend-store-uri {args.tracking_uri}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
