"""Requests to several servers, of which some do not know an optional field."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.capability_probe import CapabilityMemory
from velopt.caching.capability_probe.baseline import TryEachTime

TARGETS = 6
BODY = {"messages": [text(300, seed=number) for number in range(5)]}


class BadRequest(Exception):
    pass


@dataclass(frozen=True)
class Outcome:
    answers: list[int]
    sent: int


def _with(make: Callable[[Callable[[Exception], bool]], Any]) -> Callable[[int], Outcome]:
    def run(count: int) -> Outcome:
        sent = 0

        def request(target: int, **options: Any) -> int:
            """Both ends of a call: writing the request and reading it."""
            nonlocal sent
            sent += 1
            received = json.loads(json.dumps({**BODY, **options}))
            if "compact" in received and target % 2:
                raise BadRequest("unknown field: compact")
            return sum(map(len, received["messages"])) + target

        memory = make(lambda error: isinstance(error, BadRequest))
        answers = [
            memory.call(
                number % TARGETS,
                "compact",
                lambda target=number % TARGETS: request(target, compact=True),
                lambda target=number % TARGETS: request(target),
            )
            for number in range(count)
        ]
        return Outcome(answers, sent)

    return run


SUITE = Suite(
    technique="caching.capability_probe",
    variants=(
        Variant("try each time", _with(TryEachTime)),
        Variant("refusal remembered", _with(CapabilityMemory)),
    ),
    datasets={"small": lambda: 60, "medium": lambda: 600, "large": lambda: 2_000},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"requests_sent": r.sent},
    notes="half of the targets refuse the option; there is no network here, whose delay would be "
    "added to each request",
)
