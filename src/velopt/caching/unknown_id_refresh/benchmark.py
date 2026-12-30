"""Signed requests while the keys rotate, with some requests that carry an invented id."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.unknown_id_refresh import RotatingKeys, UnknownKey
from velopt.caching.unknown_id_refresh.baseline import EagerKeys

LIFE = 60  # seconds between two rotations
AHEAD = 20  # a new key is published this long before it is used


@dataclass(frozen=True)
class Outcome:
    answers: list[str | None]
    loads: int


def _requests(seconds: int) -> list[list[str]]:
    """The key ids of each second: eight valid requests and two with an id nobody has issued."""
    pick = random.Random(2)
    return [
        [f"key-{second // LIFE}"] * 8 + [f"invented-{pick.getrandbits(64):x}" for _ in range(2)]
        for second in range(seconds)
    ]


def _with(
    make: Callable[[Any, Callable[[], float]], Any],
) -> Callable[[list[list[str]]], Outcome]:
    async def serve(seconds: list[list[str]]) -> Outcome:
        now, loads = 0, 0

        async def load() -> dict[str, str]:
            nonlocal loads
            loads += 1
            newest = (now + AHEAD) // LIFE
            for _ in range(3):  # round trips to the issuer
                await asyncio.sleep(0)
            return {f"key-{n}": f"secret of key-{n}" for n in range(max(0, newest - 1), newest + 1)}

        keys = make(load, lambda: float(now))

        async def request(key_id: str) -> str | None:
            try:
                key: str = await keys.get(key_id)
            except UnknownKey:
                return None
            return key

        answers: list[str | None] = []
        for now, ids in enumerate(seconds):  # noqa: B007
            answers += await asyncio.gather(*map(request, ids))
        if isinstance(keys, RotatingKeys):
            await keys.aclose()
        return Outcome(answers, loads)

    return lambda seconds: asyncio.run(serve(seconds))


SUITE = Suite(
    technique="caching.unknown_id_refresh",
    variants=(
        Variant(
            "reload for each unknown id",
            _with(lambda load, clock: EagerKeys(load, max_age=60, clock=clock)),
        ),
        Variant(
            "reload with a pause",
            _with(
                lambda load, clock: RotatingKeys(
                    load, pause=15, refresh_after=60, max_age=300, clock=clock
                )
            ),
        ),
    ),
    datasets={
        "small": lambda: _requests(80),
        "medium": lambda: _requests(400),
        "large": lambda: _requests(1_500),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {
        "loads": r.loads,
        "accepted_share": sum(answer is not None for answer in r.answers) / len(r.answers),
    },
    time_is_secondary=True,
    notes="a new key is published longer ahead of its use than the pause, so that both variants "
    "accept the same requests",
)
