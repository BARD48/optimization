"""The usual way: trust the estimate. A request above the real limit fails as a whole."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from velopt.serialization.shrink_on_refusal.optimized import Passage

T = TypeVar("T")


def send_once(send: Callable[[list[str]], T], passages: Sequence[Passage]) -> T:
    """Send everything. What ``send`` raises is passed on."""
    return send([passage.text for passage in passages])
