"""Find the smallest of several encodings without finishing the larger ones.

To get the smallest result, data is often encoded in several ways, each to the end, and all but one
are thrown away. An encoding made piece by piece only grows: once it has put out as many bytes as
the best finished one, it cannot win any more and can be dropped there.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Protocol

#: Starts one way of encoding anew and yields its output piece by piece.
Alternative = Callable[[], Iterable[bytes]]


class _Compressor(Protocol):
    def compress(self, data: bytes, /) -> bytes: ...

    def flush(self) -> bytes: ...


@dataclass(frozen=True)
class Smallest:
    """``index`` of the winning alternative and its whole output."""

    index: int
    data: bytes


def smallest(alternatives: Sequence[Alternative]) -> Smallest:
    """Return the shortest output; of outputs of equal length, that of the earliest alternative.

    The answer is that of running every alternative to its end. Each is called once, in order,
    and reads its input by itself, so the source must give the same data every time. Put the one
    most likely to win first: only what is finished can be a reason to give up.

    An alternative is abandoned when its output so far is as long as the best one; its iterator is
    closed, if it can be. An error of an alternative is passed on, after its iterator is closed.
    Note that an abandoned alternative never reaches the errors it might have raised later.

    Raises ``ValueError`` without alternatives. Thread-safe if the alternatives are.
    """
    if not alternatives:
        raise ValueError("at least one alternative is needed")
    best: bytes | None = None
    winner = 0
    for index, start in enumerate(alternatives):
        output = iter(start())
        try:
            pieces: list[bytes] = []
            size = 0
            for piece in output:
                pieces.append(piece)
                size += len(piece)
                if best is not None and size >= len(best):
                    break
            else:
                if best is None or size < len(best):
                    best, winner = b"".join(pieces), index
        finally:
            close = getattr(output, "close", None)
            if close is not None:
                close()
    assert best is not None
    return Smallest(winner, best)


def _compress(
    new: Callable[[], _Compressor], source: Callable[[], Iterable[bytes]]
) -> Iterator[bytes]:
    compressor = new()
    for block in source():
        if piece := compressor.compress(block):
            yield piece
    if piece := compressor.flush():
        yield piece


def _blocks(data: bytes, block: int) -> Iterator[bytes]:
    for at in range(0, len(data), block):
        yield data[at : at + block]


def compressed(
    new: Callable[[], _Compressor],
    source: bytes | Callable[[], Iterable[bytes]],
    *,
    block: int = 1 << 16,
) -> Alternative:
    """An alternative from a compressor factory such as ``partial(zlib.compressobj, 9)``.

    ``source`` is bytes, fed in blocks of ``block`` bytes, or a function that returns the input's
    blocks anew at each call. Compressors keep data back, so output can come much later than the
    input it stands for; smaller blocks cannot make it come sooner than the compressor writes it.
    """
    if block < 1:
        raise ValueError("block must be at least 1")
    again = partial(_blocks, source, block) if isinstance(source, bytes) else source
    return partial(_compress, new, again)
