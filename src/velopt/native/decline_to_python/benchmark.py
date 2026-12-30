"""How often a body is read when the fast route declines some of them.

The fast route here is a small stand-in written in Python, so that the comparison is the same with
and without the extension: it handles bodies that are one short run of digits and declines others.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from velopt.bench import Suite, Variant
from velopt.native.decline_to_python import baseline, optimized

#: The answers, and how many reads they took.
Result = tuple[list[int], int]


def _bodies(count: int) -> list[bytes]:
    """Lists of numbers; every fourth one is written in a way the stand-in does not know."""
    return [
        b" ".join(b"%d" % (n + k) for k in range(50)) if n % 4 == 0 else b"%d" % n
        for n in range(count)
    ]


def _stand_in(body: bytes) -> int | None:
    return int(body) if len(body) < 9 and body.isdigit() else None


def _general(body: bytes) -> int:
    return sum(map(int, body.split()))


class _Source:
    """Copies a body out, as a read from a socket or a file does, and counts how often."""

    def __init__(self) -> None:
        self.reads = 0

    def reader(self, body: bytes) -> Callable[[], bytes]:
        def read() -> bytes:
            self.reads += 1
            return bytes(bytearray(body))

        return read


def _read_again(bodies: list[bytes]) -> Result:
    source = _Source()
    answers = [
        baseline.native_or_again(source.reader(body), _stand_in, _general) for body in bodies
    ]
    return answers, source.reads


def _same_bytes(bodies: list[bytes]) -> Result:
    source = _Source()
    route = optimized.NativeFirst(_stand_in, _general)
    answers = [route(source.reader(body)) for body in bodies]
    counts = route.counts()
    if sum(counts.values()) != len(bodies):
        raise AssertionError(f"the counters do not add up: {counts}")
    return answers, source.reads


def _reads_per_body(result: Result) -> Mapping[str, float]:
    answers, reads = result
    return {"reads_per_body": reads / len(answers)}


SUITE = Suite(
    technique="native.decline_to_python",
    variants=(
        Variant("whole operation again", _read_again),
        Variant("same bytes, counted", _same_bytes),
    ),
    datasets={
        "small": lambda: _bodies(1000),
        "medium": lambda: _bodies(10_000),
        "large": lambda: _bodies(60_000),
    },
    equivalent=lambda expected, result: expected[0] == result[0],
    observe=_reads_per_body,
    time_is_secondary=True,
    notes="a read here is only a copy; from a network a second read is slow or impossible",
)
