"""Send a large member of a request body piece by piece, with the exact length known in advance.

A body with a file in it, as base64 in JSON or as a part of a form, is usually built whole, and the
file is then in memory several times: raw, encoded, joined into the document and encoded to bytes.
Here only the small envelope is built. The member is read and encoded while the body is sent.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import re
import secrets
from collections.abc import AsyncIterator, Callable, Generator, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

_BLOCK = 3 << 16
_BOUNDARY = re.compile(r"[0-9A-Za-z'()+_,./:=?-]{1,70}")


class _Readable(Protocol):
    def read(self, size: int, /) -> bytes | None: ...

    def close(self) -> None: ...


class SourceSizeError(ValueError):
    """The source did not hold as many bytes as declared. The body was not completed."""


@dataclass(frozen=True)
class Source:
    """A member's content: its size in bytes, and ``open`` that returns it from the start."""

    size: int
    open: Callable[[], _Readable]

    def __post_init__(self) -> None:
        if self.size < 0:
            raise ValueError("size must not be negative")

    @classmethod
    def from_path(cls, path: str | os.PathLike[str]) -> Source:
        """A file, with the size it has now."""
        return cls(os.stat(path).st_size, lambda: open(path, "rb"))

    @classmethod
    def from_bytes(cls, data: bytes) -> Source:
        return cls(len(data), lambda: io.BytesIO(data))


@dataclass(frozen=True)
class Member:
    """Stands in a document where the base64 of the source belongs, after ``prefix``."""

    prefix: str = ""


def _member(source: Source, block: int) -> Generator[bytes, None, None]:
    """Blocks of exactly ``block`` bytes, then the rest; the sizes are checked.

    The last block is held back until the source has proved to end there, so a source that is too
    long never yields a body that looks complete.
    """
    stream = source.open()
    try:
        left = source.size
        parts: list[bytes] = []
        yield b""  # the source is open: the head may go out
        while left:
            want = min(block, left)
            parts = []
            got = 0
            while got < want:
                part = stream.read(want - got)
                if part is None:
                    raise BlockingIOError("the source is non-blocking and has no data yet")
                if not part:
                    raise SourceSizeError(f"the source ended {left - got} bytes early")
                parts.append(part)
                got += len(part)
            left -= want
            if left:
                yield b"".join(parts)
        last = b"".join(parts)
        extra = stream.read(1)
        if extra is None:
            raise BlockingIOError("the source is non-blocking and has no data yet")
        if extra:
            raise SourceSizeError(f"the source is longer than {source.size} bytes")
        yield last
    finally:
        stream.close()


class StreamedBody:
    """A request body made of a head, an encoded member and a tail.

    ``length`` is the exact number of bytes and ``content_type`` the matching header; send both.
    Iterate, with ``for`` or ``async for``, to get the bytes. Every iteration opens the source
    anew and yields the same bytes if the source does, so a request can be sent again.

    The source is closed when the body is complete, on an error and when the iterator is closed.
    A consumer that stops early should close it (``contextlib.closing`` or ``aclosing``). With
    ``async for``, reading and encoding run in a thread.

    :class:`SourceSizeError` is raised while iterating, before the body is complete, if the source
    holds more or fewer bytes than declared. The connection must then be dropped.
    """

    def __init__(
        self,
        head: bytes,
        source: Source,
        tail: bytes,
        content_type: str,
        *,
        block: int,
        encode: bool,
        forbidden: bytes = b"",
    ) -> None:
        self._head, self._source, self._tail = head, source, tail
        self._block, self._encode, self._forbidden = block, encode, forbidden
        self.content_type = content_type
        size = 4 * ((source.size + 2) // 3) if encode else source.size
        self.length = len(head) + size + len(tail)

    @property
    def headers(self) -> dict[str, str]:
        return {"Content-Type": self.content_type, "Content-Length": str(self.length)}

    def __iter__(self) -> Iterator[bytes]:
        raw = _member(self._source, self._block)
        try:
            next(raw)
            yield self._head
            seen = b"\r\n"  # what precedes the content of a form's part
            for piece in raw:
                if self._forbidden:
                    reach = len(self._forbidden) - 1
                    # Inside this piece, or begun before it and ended in it.
                    if self._forbidden in piece or self._forbidden in seen + piece[:reach]:
                        raise ValueError("the content holds the boundary of the form")
                    seen = (seen + piece[-reach:])[-reach:]
                if piece:
                    yield base64.b64encode(piece) if self._encode else piece
            yield self._tail
        finally:
            raw.close()

    async def __aiter__(self) -> AsyncIterator[bytes]:
        pieces = iter(self)
        step: asyncio.Future[bytes | None] | None = None
        try:
            while True:
                step = asyncio.ensure_future(asyncio.to_thread(next, pieces, None))
                piece = await asyncio.shield(step)
                if piece is None:
                    break
                yield piece
        finally:
            close = pieces.close  # type: ignore[attr-defined]
            if step is None or step.done():
                close()
            else:  # cancelled while a thread is inside the generator: close when it has left

                def later(done: asyncio.Future[bytes | None]) -> None:
                    if not done.cancelled():
                        done.exception()
                    close()

                step.add_done_callback(later)


def base64_body(
    document: Any,
    source: Source,
    *,
    content_type: str = "application/json",
    block: int = _BLOCK,
    default: Callable[[Any], Any] | None = None,
    **options: Any,
) -> StreamedBody:
    """A JSON body with the base64 of ``source`` where ``document`` holds a :class:`Member`.

    The bytes equal ``json.dumps(document, default=default, **options).encode()`` with the member
    replaced by the string ``prefix + base64``. There must be exactly one member, as a value.
    ``block`` is the number of source bytes per piece, rounded down to a multiple of 3 so that
    only the last piece is padded.

    Raises ``ValueError`` for another number of members or a block below 3, and what
    ``json.dumps`` raises.
    """
    if block < 3:
        raise ValueError("block must be at least 3")
    while True:
        mark = secrets.token_hex(16)
        found = 0

        def stand_in(value: Any, mark: str = mark) -> Any:
            nonlocal found
            if isinstance(value, Member):
                found += 1
                return value.prefix + mark
            if default is None:
                raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")
            return default(value)

        pieces = json.dumps(document, default=stand_in, **options).split(mark)
        if found != 1:
            raise ValueError(f"the document holds {found} members, not one")
        if len(pieces) == 2:  # else the document itself holds the mark: take another
            break
    head, tail = pieces[0].encode(), pieces[1].encode()
    return StreamedBody(head, source, tail, content_type, block=block - block % 3, encode=True)


def _quoted(value: str) -> str:
    """A name or file name in a part's header, escaped as web forms do it."""
    return value.replace("\r", "%0D").replace("\n", "%0A").replace('"', "%22")


def multipart_body(
    fields: Sequence[tuple[str, str]],
    source: Source,
    *,
    name: str,
    filename: str,
    file_type: str = "application/octet-stream",
    boundary: str | None = None,
    block: int = _BLOCK,
) -> StreamedBody:
    """A ``multipart/form-data`` body: the text ``fields``, then the file part from ``source``.

    Without ``boundary`` a random one is made. The boundary must not occur in the content: for the
    fields this is checked here, for the file while it is sent (``ValueError`` both times).

    Raises ``ValueError`` for a block below 1, a bad boundary or a line break in ``file_type``.
    """
    if block < 1:
        raise ValueError("block must be at least 1")
    if "\r" in file_type or "\n" in file_type:
        raise ValueError("file_type must not hold a line break")
    if boundary is not None and not _BOUNDARY.fullmatch(boundary):
        raise ValueError("a boundary is 1 to 70 letters, digits or '()+_,-./:=?")
    while True:
        mark = boundary or secrets.token_hex(16)
        delimiter = f"--{mark}"
        parts = [
            f'{delimiter}\r\nContent-Disposition: form-data; name="{_quoted(field)}"\r\n\r\n'
            f"{value}\r\n"
            for field, value in fields
        ]
        parts.append(
            f'{delimiter}\r\nContent-Disposition: form-data; name="{_quoted(name)}"; '
            f'filename="{_quoted(filename)}"\r\nContent-Type: {file_type}\r\n\r\n'
        )
        head = "".join(parts)
        # Each part opens with the delimiter once; any further one comes from what was given.
        if head.count(delimiter) == len(parts):
            break
        if boundary is not None:
            raise ValueError("a field, a name or the file type holds the boundary")
    return StreamedBody(
        head.encode(),
        source,
        f"\r\n{delimiter}--\r\n".encode(),
        f'multipart/form-data; boundary="{mark}"',
        block=block,
        encode=False,
        forbidden=f"\r\n{delimiter}".encode(),
    )
