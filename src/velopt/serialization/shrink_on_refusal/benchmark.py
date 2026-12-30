"""Requests near the limit of a receiver that counts bytes while the sender counts characters."""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.serialization.shrink_on_refusal.baseline import send_once
from velopt.serialization.shrink_on_refusal.optimized import (
    Passage,
    SizeRatio,
    SizeRefused,
    send_shrinking,
)

LIMIT = 6_000


@dataclass(frozen=True)
class Outcome:
    answers: list[str | None]
    sent: int


class _Receiver:
    def __init__(self) -> None:
        self.sent = 0

    def __call__(self, texts: list[str]) -> str:
        self.sent += 1
        body = "\n".join(texts).encode()
        if len(body) > LIMIT:
            raise SizeRefused
        return hashlib.sha256(body).hexdigest()


def _once(requests: list[list[Passage]]) -> Outcome:
    receiver, answers = _Receiver(), list[str | None]()
    for passages in requests:
        try:
            answers.append(send_once(receiver, passages))
        except SizeRefused:
            answers.append(None)
    return Outcome(answers, receiver.sent)


def _shrinking(requests: list[list[Passage]]) -> Outcome:
    receiver, answers, ratio = _Receiver(), list[str | None](), SizeRatio()
    for passages in requests:
        result = send_shrinking(receiver, passages, limit=LIMIT, ratio=ratio)
        answers.append(result.answer if result.left_out == 0 else f"cut {result.answer}")
    return Outcome(answers, receiver.sent)


def _requests(count: int) -> Callable[[], list[list[Passage]]]:
    def make() -> list[list[Passage]]:
        pick = random.Random(count)
        return [
            [
                Passage("Answer from the text below.", math.inf),
                Passage(text(pick.randint(200, 1_100), seed), value=2),
                Passage(text(pick.randint(50, 250), seed + 1_000), value=1),
            ]
            for seed in range(count)
        ]

    return make


SUITE = Suite(
    technique="serialization.shrink_on_refusal",
    variants=(Variant("send once", _once), Variant("shrink on refusal", _shrinking)),
    datasets={"small": _requests(12), "medium": _requests(100), "large": _requests(500)},
    # What gets through unchanged one way must get the same answer the other way.
    equivalent=lambda expected, result: all(
        answer is not None and (before is None or before == answer or answer.startswith("cut"))
        for before, answer in zip(expected.answers, result.answers, strict=True)
    ),
    observe=lambda outcome: {
        "requests": len(outcome.answers),
        "answered": sum(answer is not None for answer in outcome.answers),
        "sent": outcome.sent,
        "cut": sum((answer or "").startswith("cut") for answer in outcome.answers),
    },
    time_is_secondary=True,
    notes="a refused request is lost in the first variant; the second pays with cuts and repeats",
)
