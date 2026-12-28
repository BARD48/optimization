"""The usual way: breadth first, in the order in which nodes are found."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Hashable, Iterable
from typing import TypeVar

from velopt.concurrency.best_first_budget.optimized import Explored

N = TypeVar("N", bound=Hashable)


async def explore(
    start: Iterable[N],
    expand: Callable[[N], Awaitable[Iterable[N]]],
    score: Callable[[N], float],
    *,
    budget: int,
    deadline: float | None = None,
) -> Explored[N]:
    """The same search with a queue. ``score`` is not used."""
    frontier = deque(dict.fromkeys(start))
    seen = set(frontier)
    visited: list[N] = []
    try:
        async with asyncio.timeout_at(deadline):
            while frontier:
                if len(visited) >= budget:
                    return Explored(visited, "budget", 0)
                node = frontier.popleft()
                for neighbour in await expand(node):
                    if neighbour not in seen:
                        seen.add(neighbour)
                        frontier.append(neighbour)
                visited.append(node)
    except TimeoutError:
        return Explored(visited, "deadline", 0)
    return Explored(visited, "done", 0)
