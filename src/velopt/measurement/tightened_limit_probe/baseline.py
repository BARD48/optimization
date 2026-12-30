"""The usual way: look now and then how long the present silence is, and keep the longest."""

from __future__ import annotations

from collections.abc import Callable


def longest_seen(
    age: Callable[[], float],
    *,
    samples: int,
    every: float,
    sleep: Callable[[float], object],
) -> float:
    """The largest of ``samples`` looks at ``age()``, one every ``every`` seconds."""
    longest = 0.0
    for _ in range(samples):
        sleep(every)
        longest = max(longest, age())
    return longest


def looks_safe(longest: float, planned: float, factor: float = 10.0) -> bool:
    """Whether the planned limit is ``factor`` times above the longest silence that was seen."""
    return longest * factor <= planned
