"""Vectors from a local server: decimal text with all dimensions, or float32 bytes with a few.

The consumer needs the first quarter of the dimensions as 32 bit floats. One server knows the
compact form, another one has never heard of it and answers as it always does.
"""

from __future__ import annotations

import json
import sys
from array import array
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import vectors
from velopt.bench.servers import LocalServer, Reply, Request, ask
from velopt.io.negotiate_compact import baseline, optimized
from velopt.io.negotiate_compact.optimized import AnswerForm, CompactAnswer

Rows = list[bytes]


def as_float32(values: list[float]) -> bytes:
    """Little-endian on every machine."""
    packed = array("f", values)
    if sys.byteorder == "big":
        packed.byteswap()
    return packed.tobytes()


def forms(count: int, dims: int) -> tuple[AnswerForm[Rows], AnswerForm[Rows]]:
    """Compact and plain form of ``count`` vectors, of which ``dims`` dimensions are needed."""
    width = 4 * dims

    def split(body: bytes) -> Rows:
        return [body[start : start + width] for start in range(0, len(body), width)]

    def convert(body: bytes) -> Rows:
        return [as_float32(vector[:dims]) for vector in json.loads(body)]

    compact = AnswerForm(f"application/x-float32; dims={dims}", split, size=count * width)
    return compact, AnswerForm("application/json", convert)


@dataclass(frozen=True)
class Producer:
    """The two bodies are made beforehand, so that only the transfer and the consumer count."""

    count: int
    dims: int
    plain: bytes
    compact: bytes
    knows_compact: bool = True

    def answer(self, request: Request) -> Reply:
        wish = f"application/x-float32; dims={self.dims}"
        if self.knows_compact and wish in request.headers.get("Accept", ""):
            return Reply(self.compact, headers={"Content-Type": wish})
        return Reply(self.plain, headers={"Content-Type": "application/json"})


def make_producer(count: int, dims: int) -> Producer:
    rows = vectors(count, dims * 4)
    compact = b"".join(as_float32(row[:dims]) for row in rows)
    return Producer(count, dims, json.dumps(rows).encode(), compact)


Prepared = tuple[LocalServer, Producer]
Fetch = Callable[[str, Producer], CompactAnswer[Rows]]


def _plain(url: str, producer: Producer) -> CompactAnswer[Rows]:
    _, plain = forms(producer.count, producer.dims)
    return baseline.fetch_plain(lambda accept: ask(url, headers={"Accept": accept}), plain)


def _compact(url: str, producer: Producer) -> CompactAnswer[Rows]:
    return optimized.fetch_compact(
        lambda accept: ask(url, headers={"Accept": accept}), *forms(producer.count, producer.dims)
    )


def _variant(name: str, fetch: Fetch, knows_compact: bool) -> Variant:
    def start(made: Producer) -> Prepared:
        producer = Producer(made.count, made.dims, made.plain, made.compact, knows_compact)
        return LocalServer(producer.answer).__enter__(), producer

    def run(prepared: Prepared) -> CompactAnswer[Rows]:
        server, producer = prepared
        return fetch(server.url("/vectors"), producer)

    return Variant(name, run, start, lambda prepared: prepared[0].__exit__(None, None, None))


SUITE = Suite(
    technique="io.negotiate_compact",
    variants=(
        _variant("take the default", _plain, True),
        _variant("ask for compact", _compact, True),
        _variant("asked, not honoured", _compact, False),
    ),
    datasets={
        "small": lambda: make_producer(20, 64),
        "medium": lambda: make_producer(200, 128),
        "large": lambda: make_producer(400, 256),
    },
    equivalent=lambda expected, result: expected.value == result.value,
    observe=lambda result: {"received": result.received, "requests": result.requests},
    notes="the producer's work is not measured; it would also save the decimal text",
)
