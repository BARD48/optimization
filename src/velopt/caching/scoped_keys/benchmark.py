"""Requests of many tenants through both kinds of keys, and keys that are easy to mix up."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.scoped_keys import ScopedCache, scoped_key
from velopt.caching.scoped_keys.baseline import JoinedCache, joined_key

Scope = dict[str, object]

ADMIN: Scope = {"tenant": "t1", "role": "admin", "version": 1}
GUEST: Scope = {"tenant": "t1", "role": "guest", "version": 1}
NEXT: Scope = {"tenant": "t1", "role": "admin", "version": 2}
#: Pairs of (scope, parts) that must not get the same key.
EASY_TO_MIX_UP: list[tuple[tuple[Scope, tuple[object, ...]], tuple[Scope, tuple[object, ...]]]] = [
    ((ADMIN, ("a", "b:c")), (ADMIN, ("a:b", "c"))),
    ((ADMIN, (1,)), (ADMIN, ("1",))),
    ((ADMIN, (True,)), (ADMIN, ("True",))),
    ((ADMIN, (None,)), (ADMIN, ("None",))),
    ((ADMIN, (("a", "b"),)), (ADMIN, ("('a', 'b')",))),
    ((ADMIN, ("report",)), (GUEST, ("report",))),
    ((ADMIN, ("report",)), (NEXT, ("report",))),
]


@dataclass(frozen=True)
class Outcome:
    answers: list[str]
    mixed_up: int


def requests(count: int, seed: int = 1) -> list[tuple[Scope, tuple[str, int]]]:
    """Each tenant always comes with the same role and version, so that joined keys work too."""
    pick = random.Random(seed)
    return [
        (
            {"tenant": f"tenant-{tenant}", "role": ("admin", "guest")[tenant % 2], "version": 3},
            (f"report-{pick.randrange(10)}", pick.randrange(5)),
        )
        for tenant in (pick.randrange(50) for _ in range(count))
    ]


def _with(
    make: Callable[[Callable[[], Scope]], Any], key_of: Callable[..., object]
) -> Callable[[list[tuple[Scope, tuple[str, int]]]], Outcome]:
    def run(work: list[tuple[Scope, tuple[str, int]]]) -> Outcome:
        current: list[Scope] = [{}]
        cache = make(lambda: current[0])
        answers = []
        for scope, question in work:
            current[0] = scope
            answer = cache.get(question)
            if answer is None:
                answer = f"{scope['tenant']} as {scope['role']}: {question}"
                cache.set(question, answer)
            answers.append(answer)
        mixed_up = sum(
            key_of(a_scope, *a) == key_of(b_scope, *b)
            for (a_scope, a), (b_scope, b) in EASY_TO_MIX_UP
        )
        return Outcome(answers, mixed_up)

    return run


SUITE = Suite(
    technique="caching.scoped_keys",
    variants=(
        Variant("joined text", _with(lambda now: JoinedCache({}, current=now), joined_key)),
        Variant(
            "scoped, typed key",
            _with(
                lambda now: ScopedCache({}, fields=("tenant", "role", "version"), current=now),
                scoped_key,
            ),
        ),
    ),
    datasets={
        "small": lambda: requests(500),
        "medium": lambda: requests(5_000),
        "large": lambda: requests(20_000),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda r: {"pairs_mixed_up": r.mixed_up},
    time_is_secondary=True,
    notes=f"pairs_mixed_up: of {len(EASY_TO_MIX_UP)} pairs of different requests, how many share a "
    "key; the timed requests avoid them, or the answers would differ",
)
