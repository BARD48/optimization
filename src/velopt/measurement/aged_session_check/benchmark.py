"""Simulated statements, some of which get slower with age: fresh runs alone against both."""

from __future__ import annotations

import random
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.aged_session_check import baseline, optimized
from velopt.measurement.aged_session_check.example import SimulatedServer


@dataclass(frozen=True)
class Checked:
    fresh_medians: tuple[float, ...]
    changes_found: int
    planted: int


def statements(count: int, seed: int = 1) -> list[int | None]:
    """For each statement the execution from which it is slow, or ``None``."""
    pick = random.Random(seed)
    return [pick.randint(2, 10) if pick.random() < 0.3 else None for _ in range(count)]


def _check(planted: list[int | None], aged: bool) -> Checked:
    medians, found = [], 0
    for slow_from in planted:
        server = SimulatedServer(slow_from)
        if aged:
            report = optimized.aged_vs_fresh(server.session, server.run, clock=server.clock)
        else:
            report = baseline.fresh_only(server.session, server.run, clock=server.clock)
        medians.append(round(report.fresh_median, 9))
        found += report.changed_at is not None
    return Checked(tuple(medians), found, sum(at is not None for at in planted))


SUITE = Suite(
    technique="measurement.aged_session_check",
    variants=(
        Variant("fresh sessions only", lambda planted: _check(planted, False)),
        Variant("fresh and aged", lambda planted: _check(planted, True)),
    ),
    datasets={
        "small": lambda: statements(50),
        "medium": lambda: statements(400),
        "large": lambda: statements(3_000),
    },
    equivalent=lambda a, b: a.fresh_medians == b.fresh_medians,
    observe=lambda checked: {
        "slow_states_planted": checked.planted,
        "found": checked.changes_found,
    },
    time_is_secondary=True,
    notes="simulated clock; a planted statement is slow from a random later execution on",
)
