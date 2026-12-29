"""The usual way: the mean score over the whole test set must not fall by more than the margin."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


def average_passes(
    reference: Mapping[Any, float], candidate: Mapping[Any, float], *, margin: float
) -> bool:
    """``False`` also if the candidate lacks a case."""
    if not reference or not set(reference) <= set(candidate):
        return False
    loss = math.fsum(reference[case] - candidate[case] for case in reference) / len(reference)
    return loss <= margin
