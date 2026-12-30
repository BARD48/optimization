"""The trailer of a stream of many chunks: keep everything, or only the end."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from velopt.bench import Suite, Variant
from velopt.serialization.tail_reader import baseline, optimized

Reader = baseline.WholeStream | optimized.TailBuffer
SIZE = 4096


def _chunks(count: int) -> Iterator[bytes]:
    """Made while they are read, like a stream: only the reader decides what stays in memory."""
    for number in range(count):
        yield b"data: %012d " % number + b"x" * (80 + number % 60) + b"\n\n"
    yield b'data: {"units": %d}' % count
    yield b"\n\n"


def _read(make: Callable[[], Reader]) -> Callable[[int], tuple[bytes | None, int]]:
    def run(count: int) -> tuple[bytes | None, int]:
        reader = make()
        for chunk in _chunks(count):
            reader.feed(chunk)
        kept = reader.total if isinstance(reader, baseline.WholeStream) else len(reader.tail)
        return reader.after_last(b"data: "), kept

    return run


SUITE = Suite(
    technique="serialization.tail_reader",
    variants=(
        Variant("whole stream", _read(baseline.WholeStream)),
        Variant("bounded tail", _read(lambda: optimized.TailBuffer(SIZE))),
    ),
    datasets={"small": lambda: 5_000, "medium": lambda: 50_000, "large": lambda: 400_000},
    equivalent=lambda expected, result: expected[0] == result[0] is not None,
    observe=lambda result: {"bytes_kept": result[1]},
    time_is_secondary=True,
    notes=f"the tail holds {SIZE} bytes; compare the peak of memory",
)
