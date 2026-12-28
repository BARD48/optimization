"""Look for repeats in a stream of messages."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.memory._held import held_bytes
from velopt.memory.digest_not_payload import baseline, optimized


def _messages(count: int, words: int) -> list[dict[str, Any]]:
    """One message in four is a repeat, with its keys in another order."""
    pick, body = random.Random(count), text(words * 2, count)
    messages: list[dict[str, Any]] = []
    for number in range(count):
        if messages and pick.random() < 0.25:
            messages.append(dict(reversed(pick.choice(messages).items())))
            continue
        start = pick.randrange(len(body) // 2)
        messages.append(
            {
                "id": number,
                "sender": {"name": f"user-{number % 90}", "trusted": number % 3 == 0},
                "tags": ["a", "b", None],
                "body": body[start : start + len(body) // 2],
            }
        )
    return messages


def _use(make: Callable[[], Any]) -> Callable[[list[dict[str, Any]]], tuple[Any, list[bool]]]:
    def run(messages: list[dict[str, Any]]) -> tuple[Any, list[bool]]:
        seen = make()
        return seen, [seen.add(message) for message in messages]

    return run


SUITE = Suite(
    technique="memory.digest_not_payload",
    variants=(
        Variant("set of payloads", _use(baseline.SeenPayloads)),
        Variant("set of digests", _use(optimized.SeenDigests)),
    ),
    datasets={
        "small": lambda: _messages(500, 300),
        "medium": lambda: _messages(2000, 600),
        "large": lambda: _messages(5000, 1000),
    },
    equivalent=lambda expected, result: expected[1] == result[1],
    observe=lambda result: {"held_bytes": held_bytes(result[0])},
    time_is_secondary=True,
    notes="held_bytes is what must be kept to recognise the next repeat",
)
