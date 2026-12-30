"""The usual way: on any error, open the next source and go on from there."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from typing import TypeVar

from velopt.reliability.first_byte_fallback.optimized import UNAVAILABLE, NoSource

T = TypeVar("T")


def stream_with_retry(
    sources: Sequence[Callable[[], Iterable[T]]],
    *,
    unavailable: tuple[type[Exception], ...] = UNAVAILABLE,
) -> Iterator[T]:
    """What was already given out stays, and the next source starts again from its beginning."""
    errors: list[Exception] = []
    for open_source in sources:
        try:
            yield from open_source()
            return
        except unavailable as error:
            errors.append(error)
    raise NoSource(errors)
