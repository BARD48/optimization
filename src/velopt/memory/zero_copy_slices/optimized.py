"""Views into a buffer for code that cuts it up.

``data[a:b]`` of a ``bytes`` object is a copy. A ``memoryview`` slice is a small object that points
into the same memory, and most consumers take it as they take bytes: files, sockets, hashes,
``struct``, ``int.from_bytes``, ``bytes.join`` and ``str(view, "utf-8")``.

**Lifetime.** A view keeps the whole buffer alive, however short the view is. Use ``bytes(view)``
for a small piece that has to outlive a large buffer. A ``bytearray`` cannot change its length
while a view of it exists, and changes to its content show in the view.
"""

from __future__ import annotations

from collections.abc import Iterator


class IncompleteFrame(ValueError):
    """The buffer ends inside a frame.

    ``offset`` is where that frame starts, so a stream reader keeps ``data[offset:]`` and goes on
    when more has arrived. ``missing`` is how many bytes are known to be lacking; while the length
    prefix itself is cut, that is only the rest of the prefix.
    """

    def __init__(self, offset: int, missing: int) -> None:
        super().__init__(offset, missing)
        self.offset = offset
        self.missing = missing

    def __str__(self) -> str:
        return f"the frame at byte {self.offset} is cut short: {self.missing} or more bytes missing"


def iter_views(data: bytes | bytearray | memoryview, size: int) -> Iterator[memoryview]:
    """Yield ``data`` in consecutive views of ``size`` bytes; the last one may be shorter."""
    if size < 1:
        raise ValueError("size must be at least 1")
    view = memoryview(data).cast("B")
    return (view[start : start + size] for start in range(0, len(view), size))


def iter_frames(
    data: bytes | bytearray | memoryview, *, prefix: int = 4, max_frame: int | None = None
) -> Iterator[memoryview]:
    """Yield the body of each length-prefixed frame, without the prefix.

    A frame is its body's length as an unsigned big-endian number of ``prefix`` bytes, then the
    body. The complete frames come first; then :class:`IncompleteFrame` is raised if bytes of an
    unfinished one remain. A length above ``max_frame`` raises ``ValueError``.
    """
    if prefix < 1:
        raise ValueError("prefix must be at least 1")
    return _frames(memoryview(data).cast("B"), prefix, max_frame)


def _frames(view: memoryview, prefix: int, max_frame: int | None) -> Iterator[memoryview]:
    at, end = 0, len(view)
    while at < end:
        body = at + prefix
        if body > end:
            raise IncompleteFrame(at, body - end)
        length = int.from_bytes(view[at:body], "big")
        if max_frame is not None and length > max_frame:
            raise ValueError(f"the frame at byte {at} has {length} bytes, more than {max_frame}")
        if body + length > end:
            raise IncompleteFrame(at, body + length - end)
        yield view[body : body + length]
        at = body + length
