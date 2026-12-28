"""The usual way: the producer writes straight to the reader's connection."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Streamed:
    text: str
    produced: int  #: pieces the producer had to make altogether


def stream_directly(produce: Callable[[], Iterable[str]], drops: Sequence[int]) -> Streamed:
    """Stream an answer over connections that break after ``drops`` pieces, one after the other.

    With the connection, the answer is gone, so the reader asks again and it is made from the start.
    """
    produced = 0
    for limit in (*drops, None):
        received = []
        for piece in produce():
            produced += 1
            received.append(piece)
            if len(received) == limit:
                break
        else:
            return Streamed("".join(received), produced)
    raise ConnectionError("every connection broke")
