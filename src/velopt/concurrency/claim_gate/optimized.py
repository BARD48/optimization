"""Look at the next stage before claiming more work.

A worker that claims jobs, prepares them and passes them on can go on doing so while the next stage
is full. The prepared jobs then grow old in a queue, their claims run out, and nobody else can take
them in the meantime. This gate stands in front of the claim.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from inspect import isawaitable


class BacklogGate:
    """Closes when the backlog of the next stage reaches ``high``, opens again at ``low``.

    ``backlog()`` returns how much waits in the next stage, directly or as an awaitable. ``None`` or
    an exception mean "not known", and that counts as full for this look: work that cannot be
    passed on should stay where others can claim it. ``error`` holds the last such exception.

    Await ``ready`` before each single claim, and pass that work on before you ask again. Then the
    backlog never exceeds ``high`` by more than the number of claimers. For one event loop.
    """

    def __init__(
        self,
        backlog: Callable[[], int | Awaitable[int | None] | None],
        *,
        high: int,
        low: int | None = None,
        check_every: float = 1.0,
    ) -> None:
        """``low`` is half of ``high`` if it is not given."""
        low = high // 2 if low is None else low
        if not 0 <= low < high:
            raise ValueError("0 <= low < high must hold")
        if check_every <= 0:
            raise ValueError("check_every must be positive")
        self._backlog, self._high, self._low = backlog, high, low
        self._check_every = check_every
        self._open = True
        self._turn = asyncio.Lock()
        self._changed = asyncio.Event()
        self.error: Exception | None = None

    @property
    def open(self) -> bool:
        """How the last known backlog left the gate. It is not a new look."""
        return self._open

    async def ready(self) -> None:
        """Return when a claim makes sense. Claimers are let through in the order they came.

        While the gate is closed one of them looks every ``check_every`` seconds, or as soon as
        ``changed`` is called, and the others wait for their turn.
        """
        async with self._turn:
            while True:
                self._changed.clear()
                if await self._has_room():
                    return
                with suppress(TimeoutError):
                    async with asyncio.timeout(self._check_every):
                        await self._changed.wait()

    def changed(self) -> None:
        """Say that the next stage has taken something, so that nobody waits for the next look."""
        self._changed.set()

    async def _has_room(self) -> bool:
        try:
            answer = self._backlog()
            waiting = await answer if isawaitable(answer) else answer
        except Exception as error:
            self.error = error
            return False
        if waiting is None:
            return False
        if waiting >= self._high:
            self._open = False
        elif waiting <= self._low:
            self._open = True
        return self._open
