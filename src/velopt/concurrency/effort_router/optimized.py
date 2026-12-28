"""Chooses between no work, a light way and the thorough way before any of them has begun.

The two mistakes are not alike. Too much effort costs time; too little gives a worse answer. So
every doubt goes to the thorough way: a decision that is not sure enough, comes too late or fails.
How sure is sure enough is not guessed but read off examples whose need is known.
"""

from __future__ import annotations

import asyncio
import math
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from enum import IntEnum
from itertools import groupby
from typing import TypeVar

T = TypeVar("T")


class Effort(IntEnum):
    """What a request needs. A higher one is always good enough in place of a lower one."""

    NONE = 0
    LIGHT = 1
    DEEP = 2


#: Returns the effort a request needs and how sure that is, from 0 to 1.
Decide = Callable[[T], Awaitable[tuple[Effort, float]]]


async def choose_effort(
    request: T,
    decide: Decide[T],
    *,
    sure: float = 0.8,
    limit: float = 0.3,
    shares: Counter[str] | None = None,
) -> Effort:
    """Ask ``decide(request)`` and return its effort if it is at least ``sure``, else ``DEEP``.

    ``decide`` gets ``limit`` seconds and is cancelled then. A late decision, an exception, an
    effort that does not exist and a confidence that is not a number all mean ``DEEP``; nothing of
    that is raised. A cancellation of the caller is passed on.

    ``shares``, if given, counts what happened: ``none``, ``light``, ``deep`` (decided so),
    ``unsure``, ``late`` and ``failed`` (all three sent to the thorough way). Without state of its
    own; use one counter for each event loop.
    """
    if not limit > 0:
        raise ValueError("limit must be above 0")
    timer = asyncio.timeout(limit)
    try:
        async with timer:
            decided, confidence = await decide(request)
        effort = Effort(decided)
        reason = effort.name.lower() if confidence >= sure else "unsure"
    except Exception:
        reason = "late" if timer.expired() else "failed"
    if shares is not None:
        shares[reason] += 1
    return effort if reason in ("none", "light") else Effort.DEEP


@dataclass(frozen=True)
class RouteCalibration:
    """``sure`` keeps the promise on the examples: use it in :func:`choose_effort`.

    ``too_little`` is the share of all examples that would get less effort than they need, and
    ``spared`` the share that would be spared the thorough way. With ``sure`` infinite, nothing but
    the thorough way keeps the promise.
    """

    sure: float
    too_little: float
    spared: float


async def calibrate_routes(
    examples: Iterable[tuple[T, Effort]],
    decide: Decide[T],
    *,
    bound: float,
    limit: float = 0.3,
) -> RouteCalibration:
    """Find the lowest confidence with which at most a share of ``bound`` gets too little effort.

    ``examples`` are requests with the least effort that answers them as well as the thorough way.
    They are decided one after the other, under the same ``limit`` as later on. Raises
    ``ValueError`` without examples.
    """
    if not 0 <= bound < 1:
        raise ValueError("bound must be from 0 to below 1")
    count, routed = 0, []
    for request, needed in examples:
        count += 1
        confidence = math.nan

        async def noted(request: T) -> tuple[Effort, float]:
            nonlocal confidence
            effort, confidence = await decide(request)
            return effort, confidence

        effort = await choose_effort(request, noted, sure=-math.inf, limit=limit)
        if effort < Effort.DEEP:
            routed.append((confidence, effort < needed))
    if not count:
        raise ValueError("at least one example is needed")
    best = RouteCalibration(math.inf, 0.0, 0.0)
    wrong = spared = 0
    routed.sort(reverse=True)
    for confidence, group in groupby(routed, key=lambda example: example[0]):
        for _, too_little in group:
            wrong += too_little
            spared += 1
        if wrong > bound * count:
            break
        best = RouteCalibration(confidence, wrong / count, spared / count)
    return best
