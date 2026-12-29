"""The usual way: the system under test calls the service itself."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

Request = TypeVar("Request")
Reply = TypeVar("Reply")


async def call_directly(forward: Callable[[Request], Awaitable[Reply]], request: Request) -> Reply:
    """Every request goes out, whatever it holds and however many there were before."""
    return await forward(request)
