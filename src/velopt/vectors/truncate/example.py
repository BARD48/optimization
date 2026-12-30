"""Cut a vector whose first components matter most, and see what is kept."""

from __future__ import annotations

import math
import random

from velopt.vectors.truncate import truncate


def nested_vector(pick: random.Random, topic: list[float]) -> list[float]:
    """A made-up vector near ``topic``, with components that get smaller towards the end."""
    return [(value + pick.gauss(0, 0.2)) / (1 + n / 8) for n, value in enumerate(topic)]


def main() -> None:
    pick = random.Random(1)
    topics = [[pick.gauss(0, 1) for _ in range(512)] for _ in range(2)]
    one, two, other = (nested_vector(pick, topics[n]) for n in (0, 0, 1))
    print("components   same topic   other topic")
    for dims in (512, 128, 32):
        a, b, c = (truncate(vector, dims) for vector in (one, two, other))
        same, different = (sum(x * y for x, y in zip(a, v, strict=True)) for v in (b, c))
        print(f"{dims:10}   {same:10.3f}   {different:11.3f}")
    short = truncate(one, 32)
    print(f"length after the cut: {math.hypot(*short):.12f}")
    print(f"without scaling:      {math.hypot(*truncate(one, 32, renormalize=False)):.12f}")
    try:
        truncate(short, 64)
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
