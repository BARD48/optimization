"""The usual way: whatever is ready goes out at once."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from types import TracebackType


class EagerWriter:
    """One ``send`` for every ``write``, however small."""

    def __init__(self, send: Callable[[bytes], Awaitable[object]]) -> None:
        self._send = send

    async def write(self, data: bytes | bytearray | memoryview) -> None:
        await self._send(bytes(data))

    async def __aenter__(self) -> EagerWriter:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        return None
