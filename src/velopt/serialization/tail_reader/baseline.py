"""The usual way: keep all chunks, join them at the end, and look for the trailer."""

from __future__ import annotations


class WholeStream:
    """Collects a stream. It has the same questions as the tail, and can always answer them."""

    def __init__(self) -> None:
        self._chunks: list[bytes] = []

    def feed(self, chunk: bytes | bytearray | memoryview) -> None:
        self._chunks.append(bytes(chunk))

    @property
    def total(self) -> int:
        return sum(map(len, self._chunks))

    def after_last(self, marker: bytes) -> bytes | None:
        if not marker:
            raise ValueError("the marker is empty")
        _, found, rest = b"".join(self._chunks).rpartition(marker)
        return rest if found else None
