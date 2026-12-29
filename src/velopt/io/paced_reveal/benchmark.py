"""Text that arrives in bursts, viewed at sixty frames a second, in simulated time."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.io.paced_reveal import baseline, optimized

FRAME = 1 / 60


@dataclass(frozen=True)
class Outcome:
    text: str
    standstill: float
    jump: int
    delay: float


def _pieces(number: int, *, steady: bool = False) -> list[tuple[float, str]]:
    """Arrival times and pieces. Bursty: 20 to 120 characters, 0.2 to 0.8 seconds apart."""
    pick = random.Random(number)
    pieces, now = [], 0.0
    for _ in range(number):
        if steady:
            now += 0.03
            length = 2
        else:
            now += pick.uniform(0.2, 0.8)
            length = pick.randint(20, 120)
        pieces.append((now, "".join(pick.choice("abcde fgh") for _ in range(length))))
    return pieces


def _run(make: Callable[[], Any]) -> Callable[[list[tuple[float, str]]], Outcome]:
    def run(pieces: list[tuple[float, str]]) -> Outcome:
        view = make()
        text: list[str] = []
        arrived: list[float] = []  # for each character
        next_piece = characters = frame = jump = 0
        standstill = delay = 0.0
        changed = pieces[0][0]
        last_arrival = pieces[-1][0]
        ended = False
        while not ended or view.pending:
            now = frame * FRAME
            frame += 1
            while next_piece < len(pieces) and pieces[next_piece][0] <= now:
                view.push(pieces[next_piece][1], now)
                arrived.extend([pieces[next_piece][0]] * len(pieces[next_piece][1]))
                next_piece += 1
            if next_piece == len(pieces) and not ended:
                view.end(now)
                ended = True
            new = view.take(now)
            if new:
                for position in range(characters, characters + len(new)):
                    delay += now - arrived[position]
                characters += len(new)
                if now <= last_arrival + FRAME:
                    standstill = max(standstill, now - changed)
                changed = now
                jump = max(jump, len(new))
                text.append(new)
        return Outcome("".join(text), standstill, jump, delay / max(1, characters))

    return run


SUITE = Suite(
    technique="io.paced_reveal",
    variants=(
        Variant("show at once", _run(baseline.ShowAtOnce)),
        Variant("paced", _run(optimized.PacedReveal)),
    ),
    datasets={
        "small": lambda: _pieces(20),
        "medium": lambda: _pieces(100),
        "large": lambda: _pieces(400),
        "already steady": lambda: _pieces(300, steady=True),
    },
    equivalent=lambda expected, result: expected.text == result.text,
    observe=lambda outcome: {
        "longest_standstill_s": outcome.standstill,
        "largest_jump": outcome.jump,
        "mean_added_delay_s": outcome.delay,
    },
    time_is_secondary=True,
    notes="simulated frames; standstill until the last piece, delay from arrival to view",
)
