"""A cleaner with a hidden memory: one clean run per input against two passes in one process."""

from __future__ import annotations

from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.rerun_purity_check import baseline, optimized
from velopt.measurement.rerun_purity_check.example import Cleaner


@dataclass(frozen=True)
class Checked:
    reference: tuple[object, ...]
    leaks_found: int


def pages(lines: int) -> list[str]:
    """Two pages with lines of their own, so that only the second pass shows the memory.

    More inputs would only start more processes in the first variant, so the pages grow instead.
    """
    return ["\n".join(f"page {page} line {n}" for n in range(lines)) for page in (1, 2)]


def _once(inputs: list[str]) -> Checked:
    report = baseline.check_once(Cleaner(), inputs)
    return Checked(report.reference, int(not report.pure))


def _twice(inputs: list[str]) -> Checked:
    report = optimized.check_rerun(Cleaner(), inputs)
    return Checked(report.reference, int(not report.pure))


SUITE = Suite(
    technique="measurement.rerun_purity_check",
    variants=(Variant("fresh process each", _once), Variant("twice in one process", _twice)),
    datasets={
        "small": lambda: pages(2),
        "medium": lambda: pages(500),
        "large": lambda: pages(20_000),
    },
    equivalent=lambda a, b: a.reference == b.reference,
    observe=lambda checked: {"leaks_found": checked.leaks_found},
    time_is_secondary=True,
    notes="the planted cleaner remembers lines; the time of the first variant is process start",
)
