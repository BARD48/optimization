"""Release on the last line against a lease, for requests of which some fail or are abandoned."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.guarded_slots import baseline, leased


class Slots:
    """Counts what is taken. It has no limit, so that leaks add up instead of blocking the run."""

    def __init__(self) -> None:
        self.taken = 0

    def acquire(self) -> None:
        self.taken += 1

    def release(self) -> None:
        self.taken -= 1


@dataclass(frozen=True)
class Request:
    """``read`` is how many items the client reads of a stream; ``None`` is a plain request."""

    number: int
    fails: bool
    read: int | None = None


@dataclass(frozen=True)
class Outcome:
    answers: list[Any]
    leaked: int


def _requests(count: int) -> list[Request]:
    pick = random.Random(count)
    return [
        Request(number, pick.random() < 0.05, pick.choice([None, None, 0, 3, 99]))
        for number in range(count)
    ]


def _work(request: Request) -> int:
    if request.fails:
        raise LookupError(request.number)
    return request.number * 2


def _items(request: Request) -> Iterator[int]:
    for item in range(8):
        if request.fails and item == 5:
            raise LookupError(request.number)
        yield request.number + item


def _handle_with_lease(slots: Slots, work: Callable[[], int]) -> int:
    with leased(slots.acquire, slots.release):
        return work()


def _stream_with_lease(slots: Slots, items: Iterator[int]) -> Iterator[int]:
    with leased(slots.acquire, slots.release) as lease:
        return lease.stream(items)


def _run(handle: Callable[..., int], stream: Callable[..., Iterator[int]]) -> Callable[..., Any]:
    def run(requests: list[Request]) -> Outcome:
        slots = Slots()
        answers: list[Any] = []
        for request in requests:
            try:
                if request.read is None:
                    answers.append(handle(slots, lambda request=request: _work(request)))
                    continue
                chunks = stream(slots, _items(request))
                answers.append(
                    [chunk for _, chunk in zip(range(request.read), chunks, strict=False)]
                )
                del chunks  # the client is gone
            except LookupError as error:
                answers.append(repr(error))
        return Outcome(answers, slots.taken)

    return run


SUITE = Suite(
    technique="reliability.guarded_slots",
    variants=(
        Variant("release on the last line", _run(baseline.handle, baseline.stream)),
        Variant("lease", _run(_handle_with_lease, _stream_with_lease)),
    ),
    datasets={
        "small": lambda: _requests(1000),
        "medium": lambda: _requests(10_000),
        "large": lambda: _requests(50_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda outcome: {"slots_never_given_back": outcome.leaked},
    time_is_secondary=True,
    notes="a service with fewer slots than slots_never_given_back would have stopped answering",
)
