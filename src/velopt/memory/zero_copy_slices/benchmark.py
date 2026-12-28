"""Take messages apart and pack the wanted parts anew, by copied slices or by views."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory.zero_copy_slices import baseline, optimized


def _frame(body: bytes) -> bytes:
    return len(body).to_bytes(4, "big") + body


def _messages(count: int, body: int) -> bytes:
    """Frames that hold three frames each: a kind, a note and a body."""
    pick = random.Random(count)
    return b"".join(
        _frame(
            _frame(pick.choice((b"keep", b"drop")))
            + _frame(pick.randbytes(40))
            + _frame(pick.randbytes(pick.randint(body // 2, body)))
        )
        for _ in range(count)
    )


def _repack(frames: Callable[[Any], Iterator[Any]]) -> Callable[[bytes], bytes]:
    def run(data: bytes) -> bytes:
        parts: list[Any] = []
        for message in frames(data):
            kind, _, body = frames(message)
            if kind == b"keep":
                parts += (len(body).to_bytes(4, "big"), body)
        return b"".join(parts)

    return run


SUITE = Suite(
    technique="memory.zero_copy_slices",
    variants=(
        Variant("bytes slices", _repack(baseline.iter_frames)),
        Variant("views", _repack(optimized.iter_frames)),
    ),
    datasets={
        "small": lambda: _messages(100, 1 << 15),
        "medium": lambda: _messages(400, 1 << 17),
        "large": lambda: _messages(1000, 1 << 18),
    },
    notes="both variants copy the kept bodies once more into the result",
)
