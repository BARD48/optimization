import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.best_first_budget import baseline, explore


def run(main):
    return run_virtual(main, strict=True)


def graph(seed, count=60):
    pick = random.Random(seed)
    links = {
        node: [pick.randrange(count) for _ in range(pick.randrange(5))] for node in range(count)
    }
    scores = {node: pick.choice((0, 0.5, 1, -2, pick.random())) for node in range(count)}

    async def expand(node):
        await asyncio.sleep(0)
        return links[node]

    return links, scores, expand


def by_hand(links, scores, start, budget):
    """Look through the whole frontier for the best node each time."""
    frontier, seen, visited = [], set(), []

    def note(nodes):
        for node in nodes:
            if node not in seen:
                seen.add(node)
                frontier.append(node)

    note(start)
    while frontier and len(visited) < budget:
        best = max(frontier, key=lambda node: (scores[node], -frontier.index(node)))
        frontier.remove(best)
        visited.append(best)
        note(links[best])
    return visited


@pytest.mark.parametrize("seed", range(8))
def test_the_order_is_that_of_an_obvious_search(seed):
    async def main():
        links, scores, expand = graph(seed)
        for budget in (0, 1, 7, 1000):
            found = await explore([0, 1, 0], expand, scores.get, budget=budget)
            assert found.visited == by_hand(links, scores, [0, 1], budget)

    run(main())


@pytest.mark.parametrize("seed", range(8))
def test_with_enough_budget_it_visits_what_an_exhaustive_search_visits(seed):
    async def main():
        _, scores, expand = graph(seed)
        every = await baseline.explore([0, 1], expand, scores.get, budget=1000)
        best = await explore([0, 1], expand, scores.get, budget=1000)
        assert sorted(best.visited) == sorted(every.visited)
        assert best.stopped == every.stopped == "done" and best.left_out == 0
        exact = await explore([0, 1], expand, scores.get, budget=len(every.visited))
        assert exact.stopped == "done" and exact.visited == best.visited

    run(main())


def test_equal_scores_keep_the_order_in_which_nodes_were_found():
    async def main():
        links = {"a": ["z", "b", "y"], "z": ["c"], "b": [], "y": [], "c": []}

        async def expand(node):
            return links[node]

        found = await explore(["a"], expand, lambda _: 1.0, budget=9)
        assert found.visited == ["a", "z", "b", "y", "c"]

        class Unordered:  # nodes are never compared with each other
            pass

        nodes = [Unordered() for _ in range(5)]
        found = await explore(nodes, lambda _: asyncio.sleep(0, ()), lambda _: 0, budget=9)
        assert found.visited == nodes

    run(main())


def test_the_budget_counts_expansions_and_the_score_is_asked_once():
    async def main():
        _, scores, expand = graph(1)
        asked, expanded = [], []

        def score(node):
            asked.append(node)
            return scores[node]

        async def counting(node):
            expanded.append(node)
            return await expand(node)

        found = await explore(range(10), counting, score, budget=5)
        assert found.stopped == "budget" and len(expanded) == 5 == len(found.visited)
        assert len(asked) == len(set(asked))

    run(main())


def test_the_deadline_is_shared_and_cancels_a_running_step():
    async def main():
        cancelled = []

        async def expand(node):
            try:
                await asyncio.sleep(3)
            except asyncio.CancelledError:
                cancelled.append(node)
                raise
            return [node * 2, node * 2 + 1]

        now = asyncio.get_running_loop().time
        started = now()
        first, second = await asyncio.gather(
            *(explore([n], expand, float, budget=99, deadline=started + 10) for n in (1, 100))
        )
        assert now() - started == pytest.approx(10)
        assert first.stopped == second.stopped == "deadline"
        assert len(first.visited) == len(second.visited) == 3 and len(cancelled) == 2
        assert not set(cancelled) & {*first.visited, *second.visited}

    run(main())


def test_a_deadline_in_the_past_and_steps_that_never_wait():
    async def main():
        loop = asyncio.get_running_loop()

        async def expand(node):
            return [node + 1]

        found = await explore([1], expand, float, budget=9, deadline=loop.time() - 1)
        assert (found.visited, found.stopped) == ([], "deadline")
        found = await explore([1], expand, float, budget=9, deadline=loop.time() + 100)
        assert (len(found.visited), found.stopped) == (9, "budget")
        await asyncio.sleep(200)  # the unused timeout does not hit us later

    run(main())


def test_the_remembered_nodes_are_bounded():
    async def main():
        async def expand(node):
            return range(node * 10, node * 10 + 10)

        found = await explore([1], expand, float, budget=1000, max_seen=25)
        assert len(found.visited) == 25 and found.stopped == "done" and found.left_out > 0

    run(main())


def test_errors_and_cancellation_pass_through():
    async def main():
        async def broken(node):
            raise TimeoutError("the server, not the deadline")

        with pytest.raises(TimeoutError, match="the server"):
            await explore(
                [1], broken, float, budget=9, deadline=asyncio.get_running_loop().time() + 9
            )
        with pytest.raises(ValueError, match="not a number"):
            await explore([1], broken, lambda _: float("nan"), budget=9)

        task = asyncio.create_task(explore([1], lambda _: asyncio.sleep(100, ()), float, budget=9))
        await asyncio.sleep(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await explore([], broken, float, budget=9)).stopped == "done"
        for wrong in ({"budget": -1}, {"budget": 1, "max_seen": 0}):
            with pytest.raises(ValueError, match="budget"):
                await explore([1], broken, float, **wrong)

    run(main())
