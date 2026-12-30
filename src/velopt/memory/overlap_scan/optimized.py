"""Search a stream block by block, with an overlap so that no block border hides the marker."""

from __future__ import annotations

import zlib
from collections.abc import Iterable, Iterator
from typing import IO, cast

#: compression -> the ``wbits`` argument that makes zlib expect this kind of stream
_FORMATS = {"none": 0, "zlib": 15, "gzip": 31, "deflate": -15}


class ScanError(ValueError):
    """The compressed data is damaged or ends early, so "not found" cannot be said."""


class ScanLimit(ValueError):
    """The stream is longer than ``max_output``; a small file may have been made to explode."""


def _blocks(file: IO[bytes], size: int) -> Iterator[bytes]:
    while block := file.read(size):
        yield block


def _decompressed(blocks: Iterable[bytes], kind: str, size: int) -> Iterator[bytes]:
    """Yield the decompressed stream in pieces of at most ``size`` bytes."""
    engine = zlib.decompressobj(_FORMATS[kind])
    started = False
    for block in blocks:
        waiting = block
        while waiting:
            if engine.eof:  # a gzip file may be several streams, and zeros may follow the last
                waiting = waiting.lstrip(b"\0") if kind == "gzip" else b""
                if not waiting:
                    break
                engine = zlib.decompressobj(_FORMATS[kind])
            started = True
            try:
                yield engine.decompress(waiting, size)
                waiting = engine.unused_data if engine.eof else engine.unconsumed_tail
            except zlib.error as error:
                raise ScanError(f"the {kind} data is damaged: {error}") from error
    if not started and kind == "gzip":
        return  # an empty file is a gzip file with nothing in it
    while not engine.eof:  # all input is used up, but output may still wait inside zlib
        piece = engine.decompress(b"", size)
        if not piece:
            raise ScanError(f"the {kind} data ends early")
        yield piece


def contains_marker(
    source: IO[bytes] | Iterable[bytes],
    marker: bytes,
    *,
    compression: str = "none",
    block_size: int = 1 << 16,
    max_output: int = 1 << 30,
) -> bool:
    """Say whether ``marker`` occurs in the (decompressed) stream. Stops at the first one.

    ``source`` is a binary file, read from its current position, or an iterable of byte blocks.
    ``compression`` is ``"none"``, ``"zlib"``, ``"gzip"`` (also several streams in a row) or
    ``"deflate"`` (without header). Memory use is a few blocks, however large the stream is or
    becomes.

    Raises :class:`ScanLimit` when ``max_output`` bytes were searched without success and more
    follow, and :class:`ScanError` when compressed data is damaged or cut off. ``True`` says
    nothing about the part after the marker, which was not looked at.
    """
    if not marker:
        raise ValueError("the marker must not be empty")
    if compression not in _FORMATS:
        raise ValueError(f"compression must be one of {', '.join(_FORMATS)}, not {compression!r}")
    if block_size < 1 or max_output < 0:
        raise ValueError("block_size must be at least 1 and max_output not negative")
    blocks = _blocks(cast("IO[bytes]", source), block_size) if hasattr(source, "read") else source
    pieces = blocks if compression == "none" else _decompressed(blocks, compression, block_size)
    overlap = len(marker) - 1
    tail, searched = b"", 0
    for piece in pieces:
        too_long = searched + len(piece) > max_output
        if too_long:
            piece = piece[: max_output - searched]
        # A marker across the border lies in the tail and the first bytes: join only those.
        if marker in tail + piece[:overlap] or marker in piece:
            return True
        if too_long:
            raise ScanLimit(f"not found in {max_output} bytes, and the stream goes on")
        searched += len(piece)
        if overlap:
            tail = piece[-overlap:] if len(piece) >= overlap else (tail + piece)[-overlap:]
    return False
