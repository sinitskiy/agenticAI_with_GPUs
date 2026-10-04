"""RunPod runner — NOT IMPLEMENTED.

Fill this in against the six methods on `Runner`. An honest stub is better than
an untested implementation, so every method raises until someone has credentials
and can verify it against a real pod.

What makes this different from the HPC runner, and must be handled:

  * A pod bills from the moment it is created until it is terminated, including
    boot time and idle time. A forgotten pod costs money; a forgotten Slurm job
    costs nothing. `cancel()` is therefore mandatory, not a convenience, and
    should be safe to call twice.
  * There is no queue. `submit()` provisions a machine, waits for it to boot,
    then starts work — so PENDING here means "booting", not "waiting for a slot".
  * `cost()` must measure wall-clock from creation to termination, not just the
    duration of the work, or the ledger will understate what was spent.

Verify with `SMOKE_TEST_PROMPT.md`; it should pass unchanged except for the
Slurm-specific steps.
"""
from __future__ import annotations

from pathlib import Path

from .base import Runner, RunnerError

_MSG = ("RunPod runner is not implemented yet. "
        "Use --runner hpc, or implement runners/runpod.py.")


class RunPodRunner(Runner):
    name = "runpod"

    def connect(self) -> None:
        raise RunnerError(_MSG)

    def submit(self, script: Path, opts: dict) -> str:
        raise RunnerError(_MSG)

    def status(self, run_id: str) -> str:
        raise RunnerError(_MSG)

    def logs(self, run_id: str, tail: int = 0) -> str:
        raise RunnerError(_MSG)

    def fetch(self, run_id: str, dest: Path) -> list[Path]:
        raise RunnerError(_MSG)

    def cancel(self, run_id: str) -> None:
        raise RunnerError(_MSG)
