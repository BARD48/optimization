"""Answers in pieces from a main and a spare source. Some connections fail, early or late."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.reliability.first_byte_fallback.baseline import stream_with_retry
from velopt.reliability.first_byte_fallback.optimized import stream_with_fallback


@dataclass(frozen=True)
class Request:
    """``fails_at`` is the number of pieces the main source gives before it breaks."""

    pieces: list[str]
    fails_at: int | None

    def main(self) -> Iterator[str]:
        for number, piece in enumerate(self.pieces):
            if number == self.fails_at:
                raise ConnectionResetError("main source")
            yield f"main:{piece}"

    def spare(self) -> Iterator[str]:
        return (f"spare:{piece}" for piece in self.pieces)


@dataclass(frozen=True)
class Received:
    pieces: list[str]
    complete: bool

    @property
    def mixed(self) -> bool:
        return len({piece.split(":", 1)[0] for piece in self.pieces}) > 1


def requests(count: int, pieces: int) -> list[Request]:
    pick, text = random.Random(count), words(pieces, count)
    cuts = [None] * 8 + [0, 1]  # type: list[int | None]
    return [
        Request(text, None if (cut := pick.choice(cuts)) is None else cut * pick.randrange(pieces))
        for _ in range(count)
    ]


def _retry(work: list[Request]) -> list[Received]:
    return [Received(list(stream_with_retry([r.main, r.spare])), True) for r in work]


def _fallback(work: list[Request]) -> list[Received]:
    results = []
    for request in work:
        with stream_with_fallback([request.main, request.spare]) as stream:
            results.append(Received(list(stream), stream.complete))
    return results


def _same_or_honest(expected: list[Received], result: list[Received]) -> bool:
    """Equal answers, except where the usual way mixed two: there, the first part, marked."""
    return len(expected) == len(result) and all(
        b.pieces == a.pieces and b.complete
        if not a.mixed
        else not b.complete and a.pieces[: len(b.pieces)] == b.pieces
        for a, b in zip(expected, result, strict=True)
    )


_VARIANTS: dict[str, Callable[[list[Request]], list[Received]]] = {
    "retry anywhere": _retry,
    "before the first item only": _fallback,
}

SUITE = Suite(
    technique="reliability.first_byte_fallback",
    variants=[Variant(name, run) for name, run in _VARIANTS.items()],
    datasets={
        "small": lambda: requests(100, 100),
        "medium": lambda: requests(300, 300),
        "large": lambda: requests(700, 600),
    },
    equivalent=_same_or_honest,
    observe=lambda results: {
        "mixed_answers": sum(result.mixed for result in results),
        "marked_incomplete": sum(not result.complete for result in results),
    },
    time_is_secondary=True,
)
