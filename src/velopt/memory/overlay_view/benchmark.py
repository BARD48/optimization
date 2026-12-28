"""Many calls, each with a few settings of its own, that read some settings."""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.memory.overlay_view import Overlay
from velopt.memory.overlay_view.baseline import merged

Merge = Callable[[Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]]


@dataclass(frozen=True)
class Calls:
    settings: dict[str, dict[str, Any]]
    #: For each call its overrides and the settings it reads.
    calls: list[tuple[dict[str, dict[str, Any]], list[tuple[str, str]]]]


def _calls(groups: int, size: int, count: int, reads: int) -> Calls:
    pick = random.Random(7)
    settings = {
        f"group {g}": {f"option {n}": pick.randrange(1000) for n in range(size)}
        for g in range(groups)
    }

    def place() -> tuple[str, str]:
        return f"group {pick.randrange(groups)}", f"option {pick.randrange(size)}"

    calls = []
    for number in range(count):
        override: dict[str, dict[str, Any]] = {}
        for group, option in (place(), place(), place()):
            override.setdefault(group, {})[option] = f"of call {number}"
        own = [(group, option) for group, options in override.items() for option in options]
        calls.append((override, own + [place() for _ in range(reads)]))
    return Calls(settings, calls)


def _with(merge: Merge) -> Callable[[Calls], list[list[Any]]]:
    def run(data: Calls) -> list[list[Any]]:
        found = []
        for override, places in data.calls:
            settings = merge(data.settings, override)
            found.append([settings[group][option] for group, option in places])
        return found

    return run


SUITE = Suite(
    technique="memory.overlay_view",
    variants=(
        Variant("copy and update", _with(lambda base, own: merged(base, own, nested=True))),
        Variant("overlay view", _with(lambda base, own: Overlay(base, own, nested=True))),
    ),
    datasets={
        "small": lambda: _calls(20, 50, 200, 10),
        "medium": lambda: _calls(200, 200, 1_000, 10),
        "large": lambda: _calls(500, 1_000, 2_000, 10),
    },
    notes="each call overrides three settings and reads about a dozen; with small settings, or if "
    "a call reads nearly all of them, the copy is quicker",
)
