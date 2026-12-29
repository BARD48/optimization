"""Judge synthetic messages whose verdicts follow a hidden rule with noise, or follow nothing."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.concurrency.learned_judge import baseline, optimized
from velopt.concurrency.learned_judge.optimized import Case

#: Verdicts that may differ from the expensive judge's, as a share of all cases.
LARGEST_DISAGREEMENT = 0.05


@dataclass(frozen=True)
class Data:
    log: list[tuple[Case, bool]]
    cases: list[Case]
    truth: dict[str, bool]


@dataclass(frozen=True)
class Outcome:
    verdicts: list[bool]
    truth: list[bool]
    expensive: int


@lru_cache(maxsize=8)
def _data(logged: int, count: int, rule: bool = True, noise: float = 0.01) -> Data:
    pick = random.Random(logged + count + rule)
    hidden = [f"mark{number}" for number in range(12)]
    truth: dict[str, bool] = {}
    cases = []
    stream = words(8 * (logged + count), seed=1)
    for number in range(logged + count):
        chosen = stream[8 * number : 8 * number + 8]
        marked = pick.random() < 0.4
        if marked:
            chosen.append(pick.choice(hidden))
        case = Case(f"{' '.join(chosen)} n{number}", f"source{pick.randrange(3)}", str(number))
        yes = (marked if rule else pick.random() < 0.4) != (pick.random() < noise)
        truth[case.text] = yes
        cases.append(case)
    log = [(case, truth[case.text]) for case in cases[:logged]]
    return Data(log, cases[logged:], truth)


def _run(learned: bool) -> Callable[[Data], Outcome]:
    async def work(data: Data) -> Outcome:
        async def expensive(case: Case) -> bool:
            return data.truth[case.text]

        judge: Any
        if learned:
            judge = optimized.LearnedJudge(expensive, version="1")
            for case, yes in data.log:
                judge.add(case, yes, version="1")
            borders = judge.train()
            if borders.yes_above is not None or borders.no_below is not None:
                judge.go_live()
        else:
            judge = baseline.AlwaysExpensive(expensive, version="1")
        verdicts = [(await judge.judge(case)).yes for case in data.cases]
        return Outcome(verdicts, [data.truth[c.text] for c in data.cases], judge.counts.expensive)

    return lambda data: asyncio.run(work(data))


def _close_enough(expected: Outcome, result: Outcome) -> bool:
    differ = sum(a != b for a, b in zip(result.verdicts, result.truth, strict=True))
    return expected.truth == result.truth and differ <= LARGEST_DISAGREEMENT * len(result.truth)


SUITE = Suite(
    technique="concurrency.learned_judge",
    variants=(
        Variant("always expensive", _run(False)),
        Variant("learned on the log", _run(True)),
    ),
    datasets={
        "small": lambda: _data(500, 500),
        "medium": lambda: _data(3000, 3000),
        "large": lambda: _data(8000, 8000),
        "no_rule": lambda: _data(3000, 3000, rule=False),
    },
    equivalent=_close_enough,
    observe=lambda outcome: {
        "expensive_calls": outcome.expensive,
        "saved_share": round(1 - outcome.expensive / len(outcome.truth), 3),
        "errors": sum(a != b for a, b in zip(outcome.verdicts, outcome.truth, strict=True)),
    },
    time_is_secondary=True,
    notes="the time includes training and none of the expensive judge's; errors are verdicts that "
    "differ from it. 'small' has too few verdicts and 'no_rule' nothing to learn",
)
