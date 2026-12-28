"""A stream of bodies, one in ten of which must change: always encode, or only when needed."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import records
from velopt.serialization.pass_through import baseline, optimized

Bodies = list[bytes]
CHANGES = {"limit": 50}


def _bodies(count: int, rows: int) -> Bodies:
    return [
        json.dumps(
            {"limit": 50 if number % 10 else 500, "rows": records(rows, seed=number)}
        ).encode()
        for number in range(count)
    ]


def _check(document: dict[str, Any]) -> None:
    if not isinstance(document.get("rows"), list) or document["limit"] > 100:
        raise ValueError("not a request this gateway sends on")


def _send(forward: Callable[..., bytes]) -> Callable[[Bodies], list[tuple[bytes, bytes]]]:
    def run(bodies: Bodies) -> list[tuple[bytes, bytes]]:
        return [(body, forward(body, CHANGES, check=_check)) for body in bodies]

    return run


def _same_documents(expected: list[tuple[bytes, bytes]], result: list[tuple[bytes, bytes]]) -> bool:
    return len(expected) == len(result) and all(
        json.loads(a) == json.loads(b) for (_, a), (_, b) in zip(expected, result, strict=True)
    )


SUITE = Suite(
    technique="serialization.pass_through",
    variants=(
        Variant("always encode", _send(baseline.forward_body)),
        Variant("forward if unchanged", _send(optimized.forward_body)),
    ),
    datasets={
        "small": lambda: _bodies(10, 40),
        "medium": lambda: _bodies(20, 400),
        "large": lambda: _bodies(40, 2000),
    },
    equivalent=_same_documents,
    observe=lambda pairs: {"original_bytes_sent": sum(a == b for a, b in pairs)},
    notes="one body in ten has a member that must change",
)
