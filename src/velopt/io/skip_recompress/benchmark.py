"""Compressed answers relayed to clients of which most, but not all, accept gzip."""

from __future__ import annotations

import gzip
import json
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.io.skip_recompress.baseline import relay_repacked
from velopt.io.skip_recompress.optimized import Relayed, relay_encoded

CLIENTS = ("gzip, deflate, br", "gzip;q=0.8, *;q=0.1", "gzip", "identity")
Answer = tuple[dict[str, str], list[bytes]]


@dataclass(frozen=True)
class Outcome:
    #: For each client the encoding named in the header, and the bytes sent.
    sent: list[tuple[str | None, bytes]]
    decoded: int


def _answer(rows: int) -> Answer:
    packed = gzip.compress(json.dumps(records(rows)).encode(), 6, mtime=0)
    pieces = [packed[at : at + 65_536] for at in range(0, len(packed), 65_536)]
    headers = {"Content-Type": "application/json", "Content-Encoding": "gzip"}
    return {**headers, "Content-Length": str(len(packed))}, pieces


def _with(relay: Callable[..., Relayed]) -> Callable[[Answer], Outcome]:
    def run(answer: Answer) -> Outcome:
        headers, pieces = answer
        sent, decoded = [], 0
        for client in CLIENTS:
            relayed = relay(headers, pieces, client)
            names = {name.lower(): value for name, value in relayed.headers.items()}
            sent.append((names.get("content-encoding"), b"".join(relayed.body)))
            decoded += relayed.decoded
        return Outcome(sent, decoded)

    return run


def same_content(expected: Outcome, result: Outcome) -> bool:
    """Unpack what every client received, as its header says."""

    def content(outcome: Outcome) -> list[bytes]:
        return [gzip.decompress(b) if coding == "gzip" else b for coding, b in outcome.sent]

    def codings(outcome: Outcome) -> list[str | None]:
        return [coding for coding, _ in outcome.sent]

    return codings(expected) == codings(result) and content(expected) == content(result)


SUITE = Suite(
    technique="io.skip_recompress",
    variants=(
        Variant("unpack and pack", _with(relay_repacked)),
        Variant("pass through", _with(relay_encoded)),
    ),
    datasets={
        "small": lambda: _answer(500),
        "medium": lambda: _answer(4_000),
        "large": lambda: _answer(16_000),
    },
    equivalent=same_content,
    observe=lambda result: {
        "times_unpacked": result.decoded,
        "bytes_sent": sum(len(body) for _, body in result.sent),
    },
    notes="four clients, of which one accepts no compression",
)
