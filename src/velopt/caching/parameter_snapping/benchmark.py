"""Pictures in the width that each client asks for, behind a cache keyed by the width."""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.caching.parameter_snapping import baseline, optimized

WIDTHS = (128, 256, 512, 1024)
ROWS = 4


@dataclass(frozen=True)
class Outcome:
    widths: list[int]  # what each client got
    rendered: int


def _render(picture: bytes, width: int) -> list[bytes]:
    """Shrink every row by taking the average of the pixels that fall together."""
    row = []
    for x in range(width):
        part = picture[x * len(picture) // width : (x + 1) * len(picture) // width]
        row.append(sum(part) // len(part))
    return [bytes(row)] * ROWS


def _with(choose: Callable[[int, Sequence[int]], Any]) -> Callable[[list[int]], Outcome]:
    def run(asked: list[int]) -> Outcome:
        picture = random.Random(1).randbytes(4096)
        cache: dict[int, list[bytes]] = {}
        widths = []
        for wanted in asked:
            width = choose(wanted, WIDTHS)
            if width not in cache:
                cache[width] = _render(picture, width)
            widths.append(len(cache[width][0]))
        return Outcome(widths, len(cache))

    return run


def windows(count: int, seed: int = 1) -> list[int]:
    pick = random.Random(seed)
    return [pick.randint(100, 1000) for _ in range(count)]


def within_one_step(expected: Outcome, result: Outcome) -> bool:
    """Not equal, but as documented: the next allowed width, never a smaller one."""
    return len(expected.widths) == len(result.widths) and all(
        got == min(width for width in WIDTHS if width >= wanted)
        for wanted, got in zip(expected.widths, result.widths, strict=True)
    )


SUITE = Suite(
    technique="caching.parameter_snapping",
    variants=(
        Variant("exact width", _with(baseline.exact)),
        Variant("next of four widths", _with(optimized.snap)),
    ),
    datasets={
        "small": lambda: windows(50),
        "medium": lambda: windows(300),
        "large": lambda: windows(3_000),
    },
    equivalent=within_one_step,
    observe=lambda r: {"rendered": r.rendered},
    notes="an approximation: the results are not equal. What is checked is that each client got "
    f"the next larger one of the widths {WIDTHS}",
)
