"""Requests of which each has several parts that need the same user and permissions."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.request_memo import baseline, optimized

PARTS = 6


@dataclass(frozen=True)
class Outcome:
    pages: list[str]
    computed: int


def _with(module: Any) -> Callable[[int], Outcome]:
    async def serve(requests: int) -> Outcome:
        computed = 0

        @module.memo
        async def user(number: int) -> str:
            nonlocal computed
            computed += 1
            await asyncio.sleep(0)
            return hashlib.pbkdf2_hmac("sha256", b"user", b"%d" % number, 40).hex()

        @module.memo
        async def permissions(number: int) -> str:
            nonlocal computed
            computed += 1
            return hashlib.pbkdf2_hmac("sha256", (await user(number)).encode(), b"p", 40).hex()

        async def part(number: int, name: int) -> str:
            return f"{name} {(await user(number))[:4]} {(await permissions(number))[:4]}"

        async def request(number: int) -> str:
            with module.request_scope():
                parts = await asyncio.gather(*(part(number % 7, name) for name in range(PARTS)))
                return "\n".join(parts)

        pages = []
        for start in range(0, requests, 10):  # ten at the same time
            pages += await asyncio.gather(*(request(start + place) for place in range(10)))
        return Outcome(pages, computed)

    return lambda requests: asyncio.run(serve(requests))


SUITE = Suite(
    technique="caching.request_memo",
    variants=(
        Variant("each part computes", _with(baseline)),
        Variant("once per request", _with(optimized)),
    ),
    datasets={"small": lambda: 20, "medium": lambda: 100, "large": lambda: 600},
    equivalent=lambda expected, result: expected.pages == result.pages,
    observe=lambda r: {"computed": r.computed},
    notes=f"each request has {PARTS} parts that run as tasks of their own",
)
