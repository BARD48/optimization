"""The usual way: throw the interrupted output away and ask for all of it again."""

from __future__ import annotations

from collections.abc import Callable

from velopt.reliability.continue_from_partial.optimized import ContinuedOutput, OutputPart


def start_over(produce: Callable[[str], OutputPart], *, attempts: int = 4) -> ContinuedOutput:
    """Call the producer from the beginning until it gets through, at most ``attempts`` times."""
    usage: dict[str, float] = {}
    for number in range(1, attempts + 1):
        part = produce("")
        for name, amount in part.usage.items():
            usage[name] = usage.get(name, 0) + amount
        if part.finished or number == attempts:
            return ContinuedOutput(part.text, part.finished, number, usage)
    raise ValueError("attempts must be at least 1")
