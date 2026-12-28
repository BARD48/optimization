"""A worker behind its callers: more than half of them leave before their job begins."""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import dataclass
from queue import Empty
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.drop_abandoned.baseline import PlainQueue
from velopt.concurrency.drop_abandoned.optimized import AbandonableQueue, Counts

BLOCK = bytes(range(256)) * 256


@dataclass(frozen=True)
class Request:
    number: int
    leaves: bool
    must_run: bool


@dataclass(frozen=True)
class Outcome:
    answers: dict[int, str]
    written: list[int]
    counts: Counts


def _requests(count: int) -> list[Request]:
    pick = random.Random(count)
    return [Request(n, pick.random() < 0.6, pick.random() < 0.05) for n in range(count)]


def _variant(make: Callable[[int], Any]) -> Callable[[list[Request]], Outcome]:
    def run(requests: list[Request]) -> Outcome:
        queue = make(len(requests))
        tickets = [queue.put(request, keep=request.must_run) for request in requests]
        for request, ticket in zip(requests, tickets, strict=True):
            if request.leaves:
                queue.abandon(ticket)
        answers, written = {}, []
        while True:
            try:
                request = queue.get(timeout=0)
            except Empty:
                break
            answer = hashlib.sha256(BLOCK + request.number.to_bytes(4, "big")).hexdigest()
            if request.must_run:
                written.append(request.number)
            if not request.leaves:  # an answer for somebody who has left goes nowhere
                answers[request.number] = answer
        return Outcome(answers, written, queue.counts)

    return run


SUITE = Suite(
    technique="concurrency.drop_abandoned",
    variants=(
        Variant("run all", _variant(PlainQueue)),
        Variant("drop abandoned", _variant(AbandonableQueue)),
    ),
    datasets={
        "small": lambda: _requests(200),
        "medium": lambda: _requests(2_000),
        "large": lambda: _requests(5_000),
    },
    equivalent=lambda expected, result: (
        expected.answers == result.answers and expected.written == result.written
    ),
    observe=lambda outcome: {
        "jobs_run": outcome.counts.taken,
        "abandoned": outcome.counts.abandoned,
        "kept": outcome.counts.kept,
    },
    notes="the gain is the share of callers who leave, here a little over half",
)
