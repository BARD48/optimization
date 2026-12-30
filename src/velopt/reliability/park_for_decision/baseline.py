"""The usual way: the request waits until somebody answers."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Collection, Mapping
from typing import Any

from velopt.reliability.park_for_decision.optimized import Action, NotEntitled


class WaitInRequest:
    """Holds a place, whatever ``hold`` gives and the inputs while a person thinks.

    Nothing is written down, so a restart loses every waiting run.
    """

    def __init__(
        self,
        actions: Mapping[str, Action],
        *,
        places: int,
        hold: Callable[[], Any],
        release: Callable[[Any], object],
    ) -> None:
        self._actions = dict(actions)
        self._places = asyncio.Semaphore(places)
        self._hold, self._release = hold, release
        self._waiting: dict[str, tuple[frozenset[str], asyncio.Future[bool]]] = {}

    async def run(
        self,
        action: str,
        inputs: Any,
        *,
        deciders: Collection[str],
        ttl: float,
        ask: Callable[[str], object],
    ) -> Any:
        """Ask, wait, and perform when approved. ``None`` when rejected."""
        known = self._actions[action]
        if known.check is not None:
            known.check(inputs)
        async with self._places:
            held = self._hold()
            key = uuid.uuid4().hex
            answer: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
            self._waiting[key] = frozenset(deciders), answer
            try:
                ask(key)
                async with asyncio.timeout(ttl):
                    approved = await answer
                return known.perform(inputs) if approved else None
            finally:
                del self._waiting[key]
                self._release(held)

    def decide(self, key: str, *, by: str, approve: bool) -> None:
        deciders, answer = self._waiting[key]
        if by not in deciders:
            raise NotEntitled(f"{by!r} may not decide this")
        if not answer.done():
            answer.set_result(approve)
