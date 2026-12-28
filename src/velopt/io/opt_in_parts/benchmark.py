"""Reports with three heavy parts, asked for by callers of which most read the light ones only."""

from __future__ import annotations

import base64
import json
import random
from collections.abc import Callable
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.io.opt_in_parts.baseline import all_parts
from velopt.io.opt_in_parts.optimized import RequestedParts, requested_parts

LIGHT = ("title", "rows")


class Call(NamedTuple):
    table: list[dict[str, Any]]
    wanted: tuple[str, ...] | None  #: ``None``: a caller that does not know the choice


class Traffic(NamedTuple):
    read: list[dict[str, Any]]  #: what each caller takes out of its answer
    parts: int
    sent: int


def make(calls: int, rows: int) -> list[Call]:
    """Of ten callers seven need no heavy part, two need one, and one does not say."""
    pick = random.Random(calls)
    table = records(rows, seed=rows)
    kinds: list[tuple[str, ...] | None] = [*[()] * 7, ("table",), ("chart",), None]
    return [Call(table, kinds[pick.randrange(10)]) for _ in range(calls)]


def _chart(table: list[dict[str, Any]]) -> str:
    """A stand-in for a drawing: one line of grey pixels for each row."""
    widths = [1 + len(json.dumps(row)) % 255 for row in table]
    return base64.b64encode(b"".join(b"\x00" * w + b"\xff" * (256 - w) for w in widths)).decode()


def _rendered(table: list[dict[str, Any]]) -> str:
    return "\n".join(" | ".join(str(value) for value in row.values()) for row in table)


def _answer(build: Callable[..., RequestedParts[Any]]) -> Callable[[list[Call]], Traffic]:
    def run(calls: list[Call]) -> Traffic:
        read, parts, sent = [], 0, 0
        for table, wanted in calls:
            answer = build(
                {"title": lambda: "report", "rows": lambda table=table: len(table)},
                {
                    "table": lambda table=table: table,
                    "text": lambda table=table: _rendered(table),
                    "chart": lambda table=table: _chart(table),
                },
                wanted,
            )
            body = json.dumps(answer.parts).encode()
            parts, sent = parts + len(answer.parts), sent + len(body)
            received = json.loads(body)
            needed = received if wanted is None else (*LIGHT, *wanted)
            read.append({name: received[name] for name in needed})
        return Traffic(read, parts, sent)

    return run


SUITE = Suite(
    technique="io.opt_in_parts",
    variants=(
        Variant("everything", _answer(all_parts)),
        Variant("what is asked for", _answer(requested_parts)),
    ),
    datasets={
        "small": lambda: make(10, 50),
        "medium": lambda: make(40, 200),
        "large": lambda: make(100, 400),
    },
    equivalent=lambda expected, result: expected.read == result.read,
    observe=lambda traffic: {"parts_built": traffic.parts, "bytes_sent": traffic.sent},
    notes="time to build, write and read the answers, without a network; the callers get the same"
    " values for what they read",
)
