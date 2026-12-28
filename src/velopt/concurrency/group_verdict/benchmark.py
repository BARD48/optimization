"""Groups that are uniform, and three kinds that are not, in front of a judge that costs time."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256

from velopt.bench import Suite, Variant
from velopt.concurrency.group_verdict import baseline, optimized

UNIFORM, OTHERS = ("good", "bad", "good too"), ("half and half", "a few differ", "changes later")

#: The name of a group, and for each member its number and what the judge will find.
Groups = dict[str, list[tuple[int, str]]]
Decider = baseline.JudgeAll | optimized.GroupVerdict


@dataclass(frozen=True)
class Outcome:
    uniform: dict[str, list[str]]
    judge_calls: int
    wrong_elsewhere: int


def _groups(size: int) -> Groups:
    pick = random.Random(size)
    kinds: dict[str, Callable[[int], str]] = {
        "good": lambda _: "keep",
        "bad": lambda _: "drop",
        "good too": lambda _: "keep",
        "half and half": lambda _: pick.choice(("keep", "drop")),
        "a few differ": lambda _: "drop" if pick.random() < 0.02 else "keep",
        "changes later": lambda number: "keep" if number < size * 0.6 else "drop",
    }
    return {name: [(n, kind(n)) for n in range(size)] for name, kind in kinds.items()}


def _judge_groups(make: Callable[[], Decider]) -> Callable[[Groups], Outcome]:
    def run(groups: Groups) -> Outcome:
        calls = 0

        def judge(member: tuple[int, str]) -> str:
            nonlocal calls
            calls += 1
            digest = b"judge"
            for _ in range(50):  # stands for something slow
                digest = sha256(digest).digest()
            return member[1]

        verdicts: dict[str, list[str]] = {}
        for name, members in groups.items():
            group = make()
            found = {member: group.decide(member, judge).value for member in members}
            if group.withdrawn:
                found |= {member: group.decide(member, judge).value for member in group.inherited}
            verdicts[name] = list(found.values())
        wrong = sum(
            verdict != truth
            for name in OTHERS
            for verdict, (_, truth) in zip(verdicts[name], groups[name], strict=True)
        )
        return Outcome({name: verdicts[name] for name in UNIFORM}, calls, wrong)

    return run


SUITE = Suite(
    technique="concurrency.group_verdict",
    variants=(
        Variant("judge all", _judge_groups(baseline.JudgeAll)),
        Variant(
            "judge a sample",
            _judge_groups(lambda: optimized.GroupVerdict(pick=random.Random(1).random)),
        ),
    ),
    datasets={
        "small": lambda: _groups(100),
        "medium": lambda: _groups(300),
        "large": lambda: _groups(1000),
    },
    equivalent=lambda expected, result: expected.uniform == result.uniform,
    observe=lambda outcome: {
        "judge_calls": outcome.judge_calls,
        "wrong_elsewhere": outcome.wrong_elsewhere,
    },
    notes="three uniform groups, where both must agree, and three others, where wrong_elsewhere "
    "counts the members whose verdict is not the judge's",
)
