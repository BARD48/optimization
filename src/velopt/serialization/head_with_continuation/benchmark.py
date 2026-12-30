"""Responses with many small results and a few very large ones."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.serialization.head_with_continuation.baseline import respond
from velopt.serialization.head_with_continuation.optimized import Continuations, Excerpt


@dataclass(frozen=True)
class Load:
    results: list[str]
    budget: int


@dataclass(frozen=True)
class Response:
    parts: Sequence[str | Excerpt]
    scope: Continuations | None = None

    def size(self) -> int:
        return sum(len(str(part).encode()) for part in self.parts)

    def everything(self) -> list[str]:
        """All results in full, read through the handles where they were cut."""
        whole = []
        for part in self.parts:
            pieces = [part if isinstance(part, str) else part.text]
            handle = None if isinstance(part, str) else part.handle
            while handle and self.scope:
                more = self.scope.read(handle, 10_000)
                pieces.append(more.text)
                handle = more.handle
            whole.append("".join(pieces))
        return whole


def _whole(load: Load) -> Response:
    return Response(respond(load.results))


def _heads(load: Load) -> Response:
    scope = Continuations(max_stored=64 * 1024 * 1024)
    return Response(scope.fit(load.results, load.budget), scope)


def _load(count: int, large: int, budget: int) -> Callable[[], Load]:
    def make() -> Load:
        pick = random.Random(count)
        results = [text(pick.randint(5, 60), seed) for seed in range(count)]
        for place in pick.sample(range(count), k=max(1, count // 10)):
            results[place] = text(large, place) * 4
        return Load(results, budget)

    return make


SUITE = Suite(
    technique="serialization.head_with_continuation",
    variants=(Variant("everything", _whole), Variant("heads and handles", _heads)),
    datasets={
        "small": _load(10, 2_000, 8_000),
        "medium": _load(50, 10_000, 40_000),
        "large": _load(200, 20_000, 150_000),
    },
    equivalent=lambda expected, result: expected.everything() == result.everything(),
    observe=lambda response: {"response_bytes": response.size()},
    time_is_secondary=True,
    notes="every byte is read back through the handles before the variants count as equal",
)
