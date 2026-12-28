"""Made-up programs with a known working set, run under a row of limits."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.limit_knee.baseline import smallest_that_survived
from velopt.measurement.limit_knee.optimized import LimitSample, find_knee

MIB = 1 << 20


@dataclass(frozen=True)
class Program:
    """It cannot live without ``own``; it is slow without ``own + cached``."""

    own: int
    cached: int
    samples: tuple[LimitSample, ...]


@dataclass(frozen=True)
class Choice:
    without_cache: tuple[int | None, ...]  #: programs that read no files
    too_small: int
    programs: int


def _program(pick: random.Random, cached: bool) -> Program:
    own = pick.randrange(200, 600) * MIB
    files = pick.randrange(200, 800) * MIB if cached else 0
    samples = []
    for step in range(12):
        limit = (150 + 150 * step) * MIB
        for _ in range(3):
            done = 0 if limit < own else 10_000
            missing = max(0, own + files - limit) / files if files and done else 0.0
            again = missing * 200 * done * pick.uniform(0.9, 1.1) + pick.uniform(0, 0.2) * done
            samples.append(LimitSample(limit, done, again, again * 4e-5))
    return Program(own, files, tuple(samples))


def make_programs(count: int, seed: int = 1) -> list[Program]:
    pick = random.Random(seed)
    return [_program(pick, cached=number % 2 == 1) for number in range(count)]


def _all(
    choose: Callable[[tuple[LimitSample, ...]], int | None],
) -> Callable[[list[Program]], Choice]:
    def run(programs: list[Program]) -> Choice:
        chosen = [(program, choose(program.samples)) for program in programs]
        return Choice(
            tuple(limit for program, limit in chosen if not program.cached),
            sum(
                limit is not None and limit < 0.98 * (program.own + program.cached)
                for program, limit in chosen
            ),
            len(programs),
        )

    return run


def _facts(choice: Choice) -> Mapping[str, float]:
    return {"limits_below_working_set": choice.too_small, "programs": choice.programs}


SUITE = Suite(
    technique="measurement.limit_knee",
    variants=(
        Variant("nothing was killed", _all(smallest_that_survived)),
        Variant("knee of the costs", _all(lambda samples: find_knee(samples).limit)),
    ),
    datasets={
        "small": lambda: make_programs(60),
        "medium": lambda: make_programs(600),
        "large": lambda: make_programs(6_000),
    },
    equivalent=lambda a, b: a.without_cache == b.without_cache,
    observe=_facts,
    time_is_secondary=True,
    notes="half of the programs live from cached files; for the others both must agree",
)
