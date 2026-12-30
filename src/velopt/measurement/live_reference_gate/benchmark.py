"""Made-up sessions with a known loss; in half of them the data has changed since the floor."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.live_reference_gate.baseline import gate_against_floor
from velopt.measurement.live_reference_gate.optimized import gate_against_reference

LEVEL, LOSS, FLOOR = 0.80, 0.05, 0.775


@dataclass(frozen=True)
class Session:
    level: float  #: what the reference scores on this day
    loss: float
    seed: int

    def runs(self) -> tuple[Callable[[], float], Callable[[], float]]:
        draw = random.Random(self.seed).uniform
        return (
            lambda: self.level + draw(-0.015, 0.015),
            lambda: self.level - self.loss + draw(-0.015, 0.015),
        )


@dataclass(frozen=True)
class Verdicts:
    as_on_the_first_day: tuple[str, ...]
    wrong: int
    changed: int


def make_sessions(count: int, seed: int = 1) -> list[Session]:
    pick, sessions = random.Random(seed), []
    for number in range(count):
        level = LEVEL if number % 2 == 0 else LEVEL + pick.choice((-1, 1)) * pick.uniform(0.03, 0.1)
        sessions.append(Session(level, pick.choice((0.0, LOSS)), pick.randrange(10**9)))
    return sessions


def _all(gate: Callable[[Session], str]) -> Callable[[list[Session]], Verdicts]:
    def run(sessions: list[Session]) -> Verdicts:
        said = [(session, gate(session)) for session in sessions]
        changed = [(s, verdict) for s, verdict in said if s.level != LEVEL]
        return Verdicts(
            tuple(verdict for s, verdict in said if s.level == LEVEL),
            sum(verdict != ("fail" if s.loss else "pass") for s, verdict in changed),
            len(changed),
        )

    return run


def _floor(session: Session) -> str:
    return gate_against_floor(session.runs()[1], floor=FLOOR)


def _live(session: Session) -> str:
    reference, candidate = session.runs()
    return gate_against_reference(reference, candidate, must_see=LOSS, false_alarm=0.001).verdict


def agree(expected: Verdicts, found: Verdicts) -> bool:
    """The same verdicts, but for the few false alarms that a gate with noise has to allow."""
    pairs = zip(expected.as_on_the_first_day, found.as_on_the_first_day, strict=True)
    different = sum(a != b for a, b in pairs)
    return different <= 0.005 * len(expected.as_on_the_first_day)


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    return {"wrong_verdicts": verdicts.wrong, "sessions_after_a_change": verdicts.changed}


SUITE = Suite(
    technique="measurement.live_reference_gate",
    variants=(Variant("stored floor", _all(_floor)), Variant("live reference", _all(_live))),
    datasets={
        "small": lambda: make_sessions(100),
        "medium": lambda: make_sessions(1_000),
        "large": lambda: make_sessions(5_000),
    },
    equivalent=agree,
    observe=_facts,
    time_is_secondary=True,
    notes="while nothing has changed since the floor was written, both must say the same; one "
    "false alarm in a thousand sessions is what the live gate was told to allow",
)
