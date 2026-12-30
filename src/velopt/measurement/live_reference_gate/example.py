"""Four sessions months after somebody wrote "at least 0.82" into the build file."""

from __future__ import annotations

import random
from collections.abc import Callable

from velopt.measurement.live_reference_gate import gate_against_reference
from velopt.measurement.live_reference_gate.baseline import gate_against_floor


def version(score: float, noise: float, seed: int) -> Callable[[], float]:
    draw = random.Random(seed).gauss
    return lambda: score + draw(0, noise)


def main() -> None:
    sessions = [
        ("the data got harder, the change is fine", 0.78, 0.785, 0.005),
        ("the data got easier, the change is bad", 0.89, 0.85, 0.005),
        ("nothing moved, the change is fine", 0.84, 0.84, 0.005),
        ("a restless machine", 0.84, 0.83, 0.05),
    ]
    for title, old, new, noise in sessions:
        floor = gate_against_floor(version(new, noise, 1), floor=0.82)
        live = gate_against_reference(version(old, noise, 2), version(new, noise, 1), must_see=0.02)
        print(f"{title}:\n  stored floor: {floor}\n  live reference: {live.verdict}, {live.reason}")


if __name__ == "__main__":
    main()
