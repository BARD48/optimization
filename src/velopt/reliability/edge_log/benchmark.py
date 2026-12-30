"""One line per report against lines at the edges, with the same logger behind both."""

from __future__ import annotations

import io
import logging
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.edge_log.baseline import LogEach
from velopt.reliability.edge_log.optimized import EdgeEvent, EdgeReporter


def requests(count: int) -> list[tuple[str, bool]]:
    """Which component each request used and whether it worked. One of three goes down twice."""
    pick = random.Random(count)
    down = {number for start in (count // 5, count * 3 // 5) for number in range(start, start * 2)}
    names = [pick.choice(("cache", "search", "mail")) for _ in range(count)]
    return [(name, not (name == "search" and n in down)) for n, name in enumerate(names)]


@dataclass(frozen=True)
class Logged:
    reports: dict[str, int]
    lines: int


def _serve(
    make: Callable[[Callable[[EdgeEvent], None]], LogEach | EdgeReporter],
) -> Callable[[list[tuple[str, bool]]], Logged]:
    def run(work: list[tuple[str, bool]]) -> Logged:
        output, reports = io.StringIO(), Counter[str]()
        logger = logging.Logger("requests")
        logger.addHandler(logging.StreamHandler(output))

        def emit(event: EdgeEvent) -> None:
            reports[event.key] += event.new
            logger.warning("%s", event)

        reporter = make(emit)
        for key, ok in work:
            if ok:
                reporter.recovered(key)
            else:
                reporter.degraded(key, "connection refused")
        if isinstance(reporter, EdgeReporter):
            reporter.flush()
        return Logged(dict(reports), output.getvalue().count("\n"))

    return run


SUITE = Suite(
    technique="reliability.edge_log",
    variants=(
        Variant("log every report", _serve(LogEach)),
        Variant("log the edges", _serve(EdgeReporter)),
    ),
    datasets={
        "small": lambda: requests(2_000),
        "medium": lambda: requests(10_000),
        "large": lambda: requests(40_000),
    },
    equivalent=lambda a, b: a.reports == b.reports,
    observe=lambda result: {"log_lines": result.lines},
    notes="both logs must account for the same number of failures of each component",
)
