"""The usual way: slices of ``bytes``, each one a copy."""

from __future__ import annotations

from collections.abc import Iterator

from velopt.memory.zero_copy_slices.optimized import IncompleteFrame


def iter_views(data: bytes, size: int) -> Iterator[bytes]:
    if size < 1:
        raise ValueError("size must be at least 1")
    return (data[start : start + size] for start in range(0, len(data), size))


def iter_frames(data: bytes, *, prefix: int = 4, max_frame: int | None = None) -> Iterator[bytes]:
    at = 0
    while at < len(data):
        body = at + prefix
        if body > len(data):
            raise IncompleteFrame(at, body - len(data))
        length = int.from_bytes(data[at:body], "big")
        if max_frame is not None and length > max_frame:
            raise ValueError(f"the frame at byte {at} has {length} bytes, more than {max_frame}")
        if body + length > len(data):
            raise IncompleteFrame(at, body + length - len(data))
        yield data[body : body + length]
        at = body + length
