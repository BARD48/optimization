"""The same requests to two builds and to one program with a switch."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.request_switch.baseline import SeparateBuilds
from velopt.measurement.request_switch.optimized import Switchable

Join = Callable[[list[str]], str]


def join_with_loop(parts: list[str]) -> str:
    text = ""
    for part in parts:
        text += part
    return text


VARIANTS: dict[str, Join] = {"old": join_with_loop, "new": "".join}


@dataclass(frozen=True)
class Plan:
    requests: list[tuple[str, int]]  #: (variant, document)
    pieces: int


class Program:
    """Answers from documents that it loads when they are first asked for."""

    def __init__(self, join: Callable[[], Join], pieces: int) -> None:
        self._join, self._pieces, self.loads = join, pieces, 0
        self._documents: dict[int, list[str]] = {}

    def answer(self, document: int) -> int:
        parts = self._documents.get(document)
        if parts is None:
            self.loads += 1
            parts = [f"{document}-{number};" for number in range(self._pieces)]
            self._documents[document] = parts
        return len(self._join()(parts))


@dataclass(frozen=True)
class Outcome:
    answers: tuple[int, ...]
    programs: int
    #: How many documents a variant had to load that were already there for the other one.
    unequal_loads: int


def make_plan(count: int, seed: int = 1) -> Plan:
    pick = random.Random(seed)
    return Plan([(("old", "new")[n % 2], pick.randrange(200)) for n in range(count)], 100)


def _two_builds(plan: Plan) -> Outcome:
    builds = SeparateBuilds(lambda join: Program(lambda: join, plan.pieces), VARIANTS)
    answers = [0] * len(plan.requests)
    for name in VARIANTS:  # one build after the other
        for number, (wanted, document) in enumerate(plan.requests):
            if wanted == name:
                answers[number] = builds.program(name).answer(document)
    documents = {document for _, document in plan.requests}
    loads = sum(program.loads for program in builds.programs.values())
    return Outcome(tuple(answers), len(builds.programs), loads - len(documents))


def _one_program(plan: Plan) -> Outcome:
    switch: Switchable[Join] = Switchable("join", VARIANTS, default="old")
    program = Program(switch.current, plan.pieces)
    answers = []
    for wanted, document in plan.requests:
        with switch.use(wanted):
            answers.append(program.answer(document))
    documents = {document for _, document in plan.requests}
    return Outcome(tuple(answers), 1, program.loads - len(documents))


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {"programs_built": outcome.programs, "documents_loaded_twice": outcome.unequal_loads}


SUITE = Suite(
    technique="measurement.request_switch",
    variants=(Variant("two builds", _two_builds), Variant("one program", _one_program)),
    datasets={
        "small": lambda: make_plan(1_000),
        "medium": lambda: make_plan(20_000),
        "large": lambda: make_plan(60_000),
    },
    equivalent=lambda a, b: a.answers == b.answers,
    observe=_facts,
    time_is_secondary=True,
    notes="two builds each warm their own cache, so they differ in more than the variant",
)
