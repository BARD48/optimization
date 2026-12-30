"""A large job and then a small one: in this process, and each in a process of its own."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.fresh_process_run import baseline, optimized
from velopt.measurement.fresh_process_run.optimized import FreshRun

MIB = 1 << 20


def hold(mebibytes: int) -> int:
    """A job that needs this much memory and gives all of it back."""
    return len(b"x" * (mebibytes * MIB))


@dataclass(frozen=True)
class Runs:
    values: tuple[int, ...]
    last_growth: int | None


def _runs(done: Sequence[FreshRun[int]]) -> Runs:
    last, growth = done[-1], None
    if last.peak_rss is not None and last.peak_before is not None:
        growth = last.peak_rss - last.peak_before
    return Runs(tuple(run.value for run in done), growth)


def _here(jobs: Sequence[int]) -> Runs:
    return _runs([baseline.run_here(hold, (size,)) for size in jobs])


def _fresh(jobs: Sequence[int]) -> Runs:
    return _runs([optimized.run_fresh(hold, (size,)) for size in jobs])


def _facts(runs: Runs) -> Mapping[str, float]:
    return {} if runs.last_growth is None else {"last_job_mib": round(runs.last_growth / MIB, 1)}


SUITE = Suite(
    technique="measurement.fresh_process_run",
    variants=(Variant("same process", _here), Variant("new process", _fresh)),
    datasets={"small": lambda: (48, 8), "medium": lambda: (128, 32), "large": lambda: (256, 64)},
    equivalent=lambda expected, result: expected.values == result.values,
    observe=_facts,
    time_is_secondary=True,
    notes="last_job_mib: what the second job seems to need; it needs 8, 32 and 64 MiB",
)
