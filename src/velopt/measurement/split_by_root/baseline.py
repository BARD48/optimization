"""The usual way: shuffle all cases with a seed and cut the list."""

from __future__ import annotations

import random
from collections.abc import Sequence


def random_split(cases: Sequence[str], test_share: float = 0.2, *, seed: int = 0) -> dict[str, str]:
    """``tune`` or ``test`` for each case id."""
    order = list(cases)
    random.Random(seed).shuffle(order)
    tested = round(len(order) * test_share)
    return {case: "test" if place < tested else "tune" for place, case in enumerate(order)}
