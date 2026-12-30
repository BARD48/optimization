"""Requests of very different sizes for a consumer with a fixed capacity that it does not tell."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.reliability.degrade_in_order import baseline, optimized
from velopt.reliability.degrade_in_order.optimized import RequestPart

CAPACITY = 6_000
STEPS = (
    optimized.page_largest(4_000),
    optimized.stop_gathering(),
    optimized.notes_for_oldest(keep=0),
)
Request = list[RequestPart]
Way = baseline.CutOnAGuess | optimized.Descent


@dataclass(frozen=True)
class Outcome:
    questions: list[str]
    refusals: int
    characters: int
    without_a_trace: int


def _requests(count: int) -> list[Request]:
    pick, source = random.Random(count), text(20_000)
    requests = []
    for number in range(count):
        parts = [
            RequestPart("question", f"question {number}?", essential=True),
            RequestPart("sources", source[:600], gathering=True),
        ]
        for result in range(pick.randint(1, 12)):
            size = int(pick.choice([300, 800, 2_000, 9_000]) * pick.uniform(0.5, 1.5))
            start = pick.randrange(len(source) - size)
            parts.append(RequestPart(f"result {result}", source[start : start + size]))
        requests.append(parts)
    return requests


def _send(begin: Callable[[], Callable[[Request], Way]]) -> Callable[[list[Request]], Outcome]:
    def run(requests: list[Request]) -> Outcome:
        start, questions, refusals, characters, lost = begin(), [], 0, 0, 0
        for request in requests:
            way = start(request)
            while (units := sum(1 + part.text.count(" ") for part in way.parts)) > CAPACITY / 4:
                refusals += 1
                way.refused(units=units, capacity=CAPACITY / 4)
            questions += [part.text for part in way.parts if part.essential]
            characters += sum(len(part.text) for part in way.parts)
            results = {part.name for part in request if not (part.essential or part.gathering)}
            lost += len(results - {part.name for part in way.parts})
        return Outcome(questions, refusals, characters, lost)

    return run


SUITE = Suite(
    technique="reliability.degrade_in_order",
    variants=(
        Variant("cut the older half", _send(lambda: baseline.CutOnAGuess)),
        Variant("ordered steps", _send(lambda: optimized.Ladder(STEPS).start)),
    ),
    datasets={
        "small": lambda: _requests(50),
        "medium": lambda: _requests(500),
        "large": lambda: _requests(3000),
    },
    equivalent=lambda expected, result: expected.questions == result.questions,
    observe=lambda outcome: {
        "refusals": outcome.refusals,
        "characters_sent": outcome.characters,
        "results_gone_without_a_trace": outcome.without_a_trace,
    },
    time_is_secondary=True,
    notes="the essential part has to arrive with both; more characters sent means less was cut",
)
