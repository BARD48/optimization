"""Requests with a long history of messages, some of them equal in all fields that matter."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.bench.data import text
from velopt.caching.streamed_key import baseline, optimized

RELEVANT = ("model", "messages", "attachment", "settings")
IGNORED = ("request_id", "sent_at", "trace")

Request = dict[str, Any]


def requests(messages: int, words: int, attachment: int) -> list[Request]:
    """Three groups of two; within a group only ignored fields and the order of names differ."""
    contents = [text(words, seed=turn) for turn in range(messages)]
    result: list[Request] = []
    for number in range(6):
        group = number // 2
        request: Request = {
            "model": "large",
            "messages": [
                {"role": ("user", "assistant")[turn % 2], "content": content}
                for turn, content in enumerate(contents)
            ],
            "attachment": f"{group}" * attachment,
            "settings": {"temperature": 0.2, "limit": 500, "stop": None},
            "request_id": number,
            "sent_at": 1000.5 + number,
            "trace": {"parent": number},
        }
        result.append(request if number % 2 else dict(reversed(request.items())))
    return result


def _with(digest: Callable[..., str]) -> Callable[[list[Request]], list[str]]:
    return lambda work: [digest(request, RELEVANT, ignored=IGNORED) for request in work]


def same_groups(expected: list[str], result: list[str]) -> bool:
    """The keys look different, but the same requests must share one."""
    return [expected.index(key) for key in expected] == [result.index(key) for key in result]


SUITE = Suite(
    technique="caching.streamed_key",
    variants=(
        Variant("copy, dump, hash", _with(baseline.digest_fields)),
        Variant("stream fields", _with(optimized.digest_fields)),
    ),
    datasets={
        "small": lambda: requests(20, 60, 20_000),
        "medium": lambda: requests(200, 100, 500_000),
        "large": lambda: requests(800, 100, 2_000_000),
    },
    equivalent=same_groups,
    observe=lambda keys: {"different_keys": len(set(keys))},
    notes="few long texts favour streaming; requests of very many tiny values do not",
)
