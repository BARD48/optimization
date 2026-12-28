"""Visit the most promising nodes of a graph first, and stop when the budget is spent."""

from __future__ import annotations

import asyncio
import heapq
import itertools
from collections.abc import Awaitable, Callable, Hashable, Iterable
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

N = TypeVar("N", bound=Hashable)


@dataclass(frozen=True)
class Explored(Generic[N]):
    """What was seen of the graph."""

    #: The nodes that were expanded, in that order.
    visited: list[N]
    #: ``"done"``: nothing was left to visit. Otherwise what ended the search.
    stopped: Literal["done", "budget", "deadline"]
    #: How often a new node was left out because ``max_seen`` had been reached.
    left_out: int


async def explore(
    start: Iterable[N],
    expand: Callable[[N], Awaitable[Iterable[N]]],
    score: Callable[[N], float],
    *,
    budget: int,
    deadline: float | None = None,
    max_seen: int = 100_000,
) -> Explored[N]:
    """Expand at most ``budget`` nodes, always the one with the highest ``score`` next.

    ``expand(node)`` visits a node and returns its neighbours. ``score(node)`` is asked once for
    each node, when it is first seen, and must be cheap. Among equal scores the node that was seen
    first goes first, so the order depends only on the graph.

    ``deadline`` is a moment in the time of the running loop (``loop.time() + seconds``), so that
    several searches can share one. An expansion that is still running then is cancelled and its
    node does not count as visited. At most ``max_seen`` nodes are remembered; new ones beyond
    that are left out, which also bounds the frontier.

    An error of ``expand`` or ``score`` ends the search and is raised.
    """
    if budget < 0 or max_seen < 1:
        raise ValueError("budget must not be negative and max_seen at least 1")
    now, seen_first = asyncio.get_running_loop().time, itertools.count()
    seen: set[N] = set()
    frontier: list[tuple[float, int, N]] = []
    visited: list[N] = []
    left_out = 0

    def note(nodes: Iterable[N]) -> None:
        nonlocal left_out
        for node in nodes:
            if node in seen:
                continue
            if len(seen) >= max_seen:
                left_out += 1
                continue
            worth = score(node)
            if worth != worth:
                raise ValueError(f"the score of {node!r} is not a number")
            seen.add(node)
            heapq.heappush(frontier, (-worth, next(seen_first), node))

    note(start)
    try:
        async with asyncio.timeout_at(deadline) as limit:
            while frontier:
                if len(visited) >= budget:
                    return Explored(visited, "budget", left_out)
                if deadline is not None and now() >= deadline:
                    return Explored(visited, "deadline", left_out)
                node = heapq.heappop(frontier)[2]
                neighbours = await expand(node)
                visited.append(node)
                note(neighbours)
    except TimeoutError:
        if not limit.expired():
            raise  # it came from expand
        return Explored(visited, "deadline", left_out)
    return Explored(visited, "done", left_out)
