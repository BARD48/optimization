"""Runs a suite: equality first, then time in mirrored order, then memory in a pass of its own."""

from __future__ import annotations

import gc
import importlib.util
import json
import os
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from velopt.bench.suite import Suite, Variant
from velopt.measurement.cpu_and_wall.optimized import cpu_clock_step, loops_for
from velopt.measurement.mirrored_order.optimized import mirrored
from velopt.measurement.process_memory.optimized import process_memory


class CannotRunHere(RuntimeError):
    """The reference needs something that this machine does not have, such as a server."""


class NotEquivalent(AssertionError):
    """A variant gave another result than the reference, so its speed means nothing."""


@dataclass
class Measurement:
    """What one variant cost on one data set. ``None`` is "not measured", never zero."""

    variant: str
    size: str
    samples: int = 0
    loops: int = 0
    wall_median_s: float | None = None
    wall_min_s: float | None = None
    wall_max_s: float | None = None
    wall_p95_s: float | None = None
    cpu_s: float | None = None
    python_peak_bytes: int | None = None
    process_peak_bytes: int | None = None
    observed: dict[str, float] = field(default_factory=dict)
    errors: int = 0
    skipped: str | None = None


@dataclass
class Report:
    technique: str
    reference: str
    environment: dict[str, Any]
    settings: dict[str, Any]
    results: list[Measurement]
    notes: str = ""
    time_is_secondary: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    def of(self, variant: str, size: str) -> Measurement:
        return next(r for r in self.results if r.variant == variant and r.size == size)


def environment() -> dict[str, Any]:
    """What a reader needs to judge the numbers. No host name, user name or path."""
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "system": platform.system(),
        "release": platform.release().split("-")[0],
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "cpu_clock_step_s": cpu_clock_step(),
        "gil": getattr(sys, "_is_gil_enabled", lambda: True)(),
        "compiled_extension": importlib.util.find_spec("velopt._native") is not None,
    }


def _ready(variant: Variant, data: Any) -> Any:
    return variant.setup(data) if variant.setup else data


def _done(variant: Variant, prepared: Any) -> None:
    if variant.teardown:
        variant.teardown(prepared)


def _once(variant: Variant, data: Any) -> Any:
    prepared = _ready(variant, data)
    try:
        return variant.run(prepared)
    finally:
        _done(variant, prepared)


def _python_peak(variant: Variant, data: Any) -> int:
    """Peak of Python's own allocations during one run. Slows the run, so it is never timed."""
    prepared = _ready(variant, data)
    try:
        gc.collect()
        tracemalloc.start()
        try:
            before = tracemalloc.get_traced_memory()[0]
            tracemalloc.reset_peak()
            result = variant.run(prepared)
            peak = tracemalloc.get_traced_memory()[1]
            del result
        finally:
            tracemalloc.stop()
        return max(0, peak - before)
    finally:
        _done(variant, prepared)


def _percentile(values: Sequence[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(share * (len(ordered) - 1)))]


def _bound(run: Callable[[Any], Any], given: Any) -> Callable[[], Any]:
    return lambda: run(given)


def _time_all(
    variants: Sequence[Variant], data: Any, rounds: int, sample_seconds: float, step: float
) -> dict[str, Measurement]:
    prepared = {variant.name: _ready(variant, data) for variant in variants}
    by_name = {variant.name: variant for variant in variants}
    try:
        calls: dict[str, Callable[[], Any]] = {
            name: _bound(by_name[name].run, given) for name, given in prepared.items()
        }
        loops = {name: loops_for(call, sample_seconds) for name, call in calls.items()}
        wall: dict[str, list[float]] = {name: [] for name in calls}
        cpu: dict[str, float] = dict.fromkeys(calls, 0.0)
        for name in mirrored(list(calls), rounds):
            call, count = calls[name], loops[name]
            gc.collect()
            cpu_start, wall_start = time.process_time(), time.perf_counter()
            for _ in range(count):
                call()
            taken = time.perf_counter() - wall_start
            cpu[name] += time.process_time() - cpu_start
            wall[name].append(taken / count)
    finally:
        for variant in variants:
            _done(variant, prepared[variant.name])
    measured = {}
    for name, values in wall.items():
        runs = len(values) * loops[name]
        elapsed = sum(values) * loops[name]
        # CPU is added up over all samples; near the clock's step it would be a guess.
        clear = cpu[name] >= 5 * step or elapsed >= 20 * step
        measured[name] = Measurement(
            variant=name,
            size="",
            samples=len(values),
            loops=loops[name],
            wall_median_s=statistics.median(values),
            wall_min_s=min(values),
            wall_max_s=max(values),
            wall_p95_s=_percentile(values, 0.95) if len(values) >= 20 else None,
            cpu_s=cpu[name] / runs if clear else None,
        )
    return measured


def isolated_peak(technique: str, variant: str, size: str, timeout: float = 600) -> int | None:
    """Peak resident memory of a fresh process that makes the data and runs one variant once.

    The peak of the same process without the run is taken off, so what is left is the variant's.
    """
    peaks = []
    for run in ("no", "yes"):
        command = [sys.executable, "-m", "velopt.bench.worker", technique, variant, size, run]
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
        if done.returncode != 0:
            raise RuntimeError(f"{technique} {variant} {size}: {done.stderr.strip()[-500:]}")
        peaks.append(json.loads(done.stdout.splitlines()[-1])["peak_rss"])
    without, with_run = peaks
    return None if without is None or with_run is None else max(0, with_run - without)


def run_suite(
    suite: Suite,
    *,
    sizes: Iterable[str] | None = None,
    rounds: int = 5,
    sample_seconds: float = 0.05,
    memory: bool = True,
    isolate: bool = False,
) -> Report:
    """Compare the suite's variants. Raises :class:`NotEquivalent` before anything is timed."""
    chosen = list(suite.datasets) if sizes is None else list(sizes)
    unknown = [size for size in chosen if size not in suite.datasets]
    if unknown:
        raise ValueError(f"{suite.technique} has no data set {', '.join(unknown)}")
    step = cpu_clock_step()
    results: list[Measurement] = []
    reasons = {v.name: v.unavailable() if v.unavailable else None for v in suite.variants}
    reference = suite.variants[0]
    if reasons[reference.name]:
        raise CannotRunHere(
            f"{suite.technique}: the reference cannot run: {reasons[reference.name]}"
        )
    runnable = [variant for variant in suite.variants if not reasons[variant.name]]
    for size in chosen:
        data = suite.datasets[size]()
        expected = _once(reference, data)
        observed = {reference.name: dict(suite.observe(expected)) if suite.observe else {}}
        for variant in runnable[1:]:
            result = _once(variant, data)
            if not suite.equivalent(expected, result):
                raise NotEquivalent(
                    f"{suite.technique}: {variant.name} differs from {reference.name} on {size}"
                )
            observed[variant.name] = dict(suite.observe(result)) if suite.observe else {}
            del result
        del expected
        timed = _time_all(runnable, data, rounds, sample_seconds, step)
        for variant in suite.variants:
            reason = reasons[variant.name]
            if reason:
                results.append(Measurement(variant=variant.name, size=size, skipped=reason))
                continue
            entry = timed[variant.name]
            entry.size, entry.observed = size, observed[variant.name]
            if memory:
                entry.python_peak_bytes = _python_peak(variant, data)
            if isolate:
                entry.process_peak_bytes = isolated_peak(suite.technique, variant.name, size)
            results.append(entry)
    return Report(
        technique=suite.technique,
        reference=reference.name,
        environment=environment(),
        settings={
            "order": "mirrored (A B B A)",
            "rounds": rounds,
            "sample_seconds": sample_seconds,
            "python_memory": "tracemalloc, one separate untimed run" if memory else None,
            "process_memory": "fresh process, minus the same process without the run"
            if isolate
            else None,
        },
        results=results,
        notes=suite.notes,
        time_is_secondary=suite.time_is_secondary,
    )


def _seconds(value: float | None) -> str:
    if value is None:
        return "n/a"
    for limit, scale, unit in ((1.0, 1, "s"), (1e-3, 1e3, "ms"), (1e-6, 1e6, "us")):
        if value >= limit:
            return f"{value * scale:.3g} {unit}"
    return f"{value * 1e9:.3g} ns"


def _bytes(value: int | None) -> str:
    if value is None:
        return "n/a"
    amount = float(value)
    for unit in ("B", "KiB", "MiB"):
        if amount < 1024:
            return f"{amount:.0f} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{amount:.2f} GiB"


def render(report: Report) -> str:
    """The report as a plain table, smallest data set first."""
    heads = ("size", "variant", "wall", "vs ref", "cpu", "python peak", "process peak", "observed")
    rows: list[tuple[str, ...]] = [heads]
    for result in report.results:
        if result.skipped:
            rows.append((result.size, result.variant, f"skipped: {result.skipped}", *[""] * 5))
            continue
        base = report.of(report.reference, result.size).wall_median_s
        ratio = "1.00x"
        if result.variant != report.reference and base and result.wall_median_s:
            ratio = f"{result.wall_median_s / base:.2f}x"
        rows.append(
            (
                result.size,
                result.variant,
                _seconds(result.wall_median_s),
                ratio,
                _seconds(result.cpu_s),
                _bytes(result.python_peak_bytes),
                _bytes(result.process_peak_bytes),
                ", ".join(f"{k}={v:g}" for k, v in result.observed.items()),
            )
        )
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    lines = [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]
    lines.insert(1, "  ".join("-" * width for width in widths))
    title = f"{report.technique}  (reference: {report.reference}; vs ref below 1 is faster)"
    if report.time_is_secondary:
        title += "\nthe point here is what was observed, not the time"
    return "\n".join([title, *lines, *([f"note: {report.notes}"] if report.notes else [])])


def peak_of_this_process() -> int | None:
    return process_memory().peak_rss
