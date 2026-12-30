"""The usual way: open a session, send the request, close the session."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

S = TypeVar("S")
R = TypeVar("R")


async def call_once(
    open: Callable[[str, str], Awaitable[S]],
    close: Callable[[S], Awaitable[object]],
    endpoint: str,
    identity: str,
    request: Callable[[S], Awaitable[R]],
) -> R:
    """The result of ``request`` in a session of its own."""
    session = await open(endpoint, identity)
    try:
        return await request(session)
    finally:
        await close(session)
