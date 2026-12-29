"""The usual way: every delegated output goes back to the coordinator, which writes the answer."""

from __future__ import annotations

import dataclasses
from collections.abc import AsyncGenerator, Mapping

from velopt.concurrency.final_delegation.optimized import (
    Check,
    Decide,
    Delegation,
    Entry,
    Step,
    coordinate,
)


def coordinate_and_rewrite(
    decide: Decide,
    steps: Mapping[str, Step],
    history: list[Entry],
    *,
    check: Check | None = None,
    max_rounds: int = 4,
) -> AsyncGenerator[str, None]:
    """The same loop with every declaration taken away, so that no output is passed on."""

    async def always_back(entries):  # type: ignore[no-untyped-def]
        decision = await decide(entries)
        if isinstance(decision, list | tuple):
            return [dataclasses.replace(call, answers_alone=False) for call in decision]
        return decision

    return coordinate(always_back, steps, history, check=check, max_rounds=max_rounds)


__all__ = ["Delegation", "coordinate_and_rewrite"]
