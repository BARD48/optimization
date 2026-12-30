"""Adding up RSS against adding up PSS, for worker groups whose real memory is known."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.process_memory import baseline, optimized


@dataclass(frozen=True)
class WorkerGroup:
    """The ``status`` and ``smaps_rollup`` texts of forked workers, and what they hold together."""

    files: tuple[tuple[str, str], ...]
    truth: int


@dataclass(frozen=True)
class Reading:
    resident: tuple[int, ...]
    claimed: int
    truth: int


def worker_group(processes: int, shared_kib: int, private_kib: int) -> WorkerGroup:
    """Workers with the same ``shared_kib`` in common and ``private_kib`` of their own.

    ``shared_kib`` should be a multiple of ``processes``, because /proc shows whole KiB.
    """
    resident, proportional = shared_kib + private_kib, shared_kib // processes + private_kib
    status = (
        "Name:\tworker\nUmask:\t0022\nState:\tS (sleeping)\nPid:\t{pid}\nThreads:\t4\n"
        f"VmPeak:\t{resident * 3:>8} kB\nVmSize:\t{resident * 3:>8} kB\nVmLck:\t       0 kB\n"
        f"VmHWM:\t{resident + 512:>8} kB\nVmRSS:\t{resident:>8} kB\nRssAnon:\t{private_kib:>8} kB\n"
        "VmSwap:\t       0 kB\nvoluntary_ctxt_switches:\t150\n"
    )
    rollup = (
        "55d0c0a00000-7ffd5a1f0000 ---p 00000000 00:00 0                  [rollup]\n"
        f"Rss:            {resident:>8} kB\nPss:            {proportional:>8} kB\n"
        f"Pss_Dirty:      {private_kib:>8} kB\nShared_Clean:   {shared_kib:>8} kB\n"
        f"Shared_Dirty:          0 kB\nPrivate_Clean:         0 kB\n"
        f"Private_Dirty:  {private_kib:>8} kB\nSwap:                  0 kB\n"
    )
    files = tuple((status.format(pid=1000 + number), rollup) for number in range(processes))
    return WorkerGroup(files, (shared_kib + processes * private_kib) * 1024)


def _add_rss(group: WorkerGroup) -> Reading:
    statuses = [status for status, _ in group.files]
    resident = tuple(baseline.resident(status) for status in statuses)
    return Reading(resident, sum(resident), group.truth)


def _add_pss(group: WorkerGroup) -> Reading:
    snapshots = [optimized.parse_linux(status, rollup) for status, rollup in group.files]
    return Reading(
        tuple(snapshot.rss or 0 for snapshot in snapshots),
        optimized.total(snapshots) or 0,
        group.truth,
    )


def same_processes(expected: Reading, result: Reading) -> bool:
    """Both must read the same RSS for each process; only the sum over the group may differ."""
    return expected.resident == result.resident and expected.truth == result.truth


def _error(reading: Reading) -> Mapping[str, float]:
    return {"error_pct": round(100 * abs(reading.claimed - reading.truth) / reading.truth, 3)}


SUITE = Suite(
    technique="measurement.process_memory",
    variants=(Variant("add up RSS", _add_rss), Variant("add up PSS", _add_pss)),
    datasets={
        "small": lambda: worker_group(100, 200_000, 10_000),
        "medium": lambda: worker_group(1_000, 200_000, 10_000),
        "large": lambda: worker_group(8_000, 800_000, 10_000),
    },
    equivalent=same_processes,
    observe=_error,
    time_is_secondary=True,
    notes="error_pct: how far the sum is from what the group really holds; reading PSS costs more",
)
