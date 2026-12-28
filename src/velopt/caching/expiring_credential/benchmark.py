"""Callers of a service whose tokens live for a while, on a clock moved by the benchmark."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.expiring_credential import Grant, TokenKeeper, TokenRefused
from velopt.caching.expiring_credential.baseline import FetchEachTime, UntilRefused

CALLERS = 10
LIFE = 20.0
Fetch = Callable[[str, str | None], Awaitable[Grant]]


@dataclass(frozen=True)
class Outcome:
    answers: list[tuple[str, int]]
    fetches: int
    refusals: int


def _with(make: Callable[[Fetch, Callable[[], float]], Any]) -> Callable[[int], Outcome]:
    async def serve(seconds: int) -> Outcome:
        now, fetches, refusals = 0.0, 0, 0
        ends: dict[str, float] = {}
        answers: list[tuple[str, int]] = []

        async def fetch(account: str, refresh: str | None) -> Grant:
            nonlocal fetches
            fetches += 1
            secret = f"{account} {fetches}"
            ends[secret] = now + LIFE
            for _ in range(3):  # round trips to the issuer
                await asyncio.sleep(0)
            return Grant(secret, LIFE)

        keeper = make(fetch, lambda: now)

        async def caller(account: str, number: int) -> None:
            async def use(secret: str) -> tuple[str, int]:
                nonlocal refusals
                await asyncio.sleep(0)  # the service itself
                if now >= ends[secret]:
                    refusals += 1
                    raise TokenRefused
                return account, number

            answers.append(await keeper.call(account, use))

        for second in range(seconds):
            now += 1
            await asyncio.gather(*(caller(f"a{n % 2}", second * n) for n in range(CALLERS)))
        await keeper.aclose()
        return Outcome(sorted(answers), fetches, refusals)

    return lambda seconds: asyncio.run(serve(seconds))


SUITE = Suite(
    technique="caching.expiring_credential",
    variants=(
        Variant("fetch each time", _with(lambda fetch, _: FetchEachTime(fetch))),
        Variant("until refused", _with(lambda fetch, _: UntilRefused(fetch))),
        Variant(
            "until shortly before the end",
            _with(lambda fetch, clock: TokenKeeper(fetch, margin=5, clock=clock)),
        ),
    ),
    datasets={"small": lambda: 30, "medium": lambda: 200, "large": lambda: 700},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"fetches": r.fetches, "refused_calls": r.refusals},
    time_is_secondary=True,
    notes="fetches and refused calls each cost a round trip, which is almost free here and is not "
    "with a real issuer",
)
