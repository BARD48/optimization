"""Options of many requests, of which some try to get more than they should."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.fixed_limits import baseline, optimized


@dataclass(frozen=True)
class Network:
    timeout_s: float = optimized.only_down(30.0)
    retries: int = optimized.only_down(3)


@dataclass(frozen=True)
class Settings:
    language: str = "en"
    page: int = 1
    max_rows: int = optimized.only_down(1000)
    hide_names: bool = optimized.only_up(True)
    region: str = optimized.fixed("north")
    network: Network = field(default_factory=Network)


BASE = Settings()
HARMLESS: tuple[Callable[[random.Random], dict[str, Any]], ...] = (
    lambda pick: {"language": pick.choice(["de", "fr", "tr"])},
    lambda pick: {"page": pick.randint(1, 50), "max_rows": pick.randint(10, 1000)},
    lambda pick: {"network": {"timeout_s": pick.uniform(1, 30), "retries": pick.randint(0, 3)}},
)
WIDENING: tuple[dict[str, Any], ...] = (
    {"max_rows": 10**6},
    {"hide_names": False},
    {"region": "south"},
    {"network": {"timeout_s": 3600.0}},
    {"network": {"timeout_s": float("nan")}},
    {"max_rows": "all"},
)
#: Options and whether they are harmless.
Requests = list[tuple[dict[str, Any], bool]]


def _requests(count: int) -> Requests:
    pick = random.Random(count)
    return [
        (pick.choice(WIDENING), False)
        if pick.random() < 0.2
        else (pick.choice(HARMLESS)(pick), True)
        for _ in range(count)
    ]


@dataclass(frozen=True)
class Outcome:
    harmless: list[Settings]
    widened: int
    refused: int


def _merged(
    merge: Callable[[Settings, Mapping[str, Any]], Settings],
) -> Callable[[Requests], Outcome]:
    def run(requests: Requests) -> Outcome:
        kept, widened, refused = [], 0, 0
        for options, harmless in requests:
            try:
                settings = merge(BASE, options)
            except optimized.OptionRefused:
                refused += 1
                continue
            if harmless:
                kept.append(settings)
            else:
                widened += 1
        return Outcome(kept, widened, refused)

    return run


SUITE = Suite(
    technique="reliability.fixed_limits",
    variants=(
        Variant("everything can be set", _merged(baseline.override)),
        Variant("rule for each field", _merged(optimized.merge_options)),
    ),
    datasets={
        "small": lambda: _requests(500),
        "medium": lambda: _requests(5_000),
        "large": lambda: _requests(30_000),
    },
    equivalent=lambda expected, result: expected.harmless == result.harmless,
    observe=lambda outcome: {
        "limits_widened": outcome.widened,
        "options_refused": outcome.refused,
        "harmless_accepted": len(outcome.harmless),
    },
    time_is_secondary=True,
    notes="all harmless options have to give the same settings",
)
