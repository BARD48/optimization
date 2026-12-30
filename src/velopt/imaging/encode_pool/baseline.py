"""The two usual ways: encode in the producer's own thread, or hand everything to a pool at once."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

Raw = TypeVar("Raw")
Encoded = TypeVar("Encoded")


def encode_inline(encode: Callable[[Raw], Encoded], images: Iterable[Raw]) -> Iterator[Encoded]:
    """One raw image at a time, but the producer stands still during every encoding."""
    for image in images:
        yield encode(image)


def encode_unbounded(
    encode: Callable[[Raw], Encoded], images: Iterable[Raw], *, workers: int = 2
) -> Iterator[Encoded]:
    """``Executor.map`` reads all of ``images`` before the first result is taken."""
    with ThreadPoolExecutor(workers) as pool:
        yield from pool.map(encode, images)
