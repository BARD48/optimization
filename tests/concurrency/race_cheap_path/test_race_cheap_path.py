import asyncio
import itertools

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.race_cheap_path import baseline, race_verified


def run(main):
    return run_virtual(main, strict=True)


class Way:
    """Takes ``seconds``, then returns or raises ``result``; remembers how it ended."""

    def __init__(self, seconds, result, cleanup=0.0):
        self.seconds, self.result, self.cleanup = seconds, result, cleanup
        self.ended = None

    async def __call__(self):
        self.ended = "running"
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            await asyncio.sleep(self.cleanup)
            self.ended = "cancelled"
            raise
        self.ended = "finished"
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def good(result):
    if result == "broken check":
        raise ArithmeticError("the check itself failed")
    return result == "right"


CHEAP = ["right", "wrong", "broken check", OSError("shortcut")]


@pytest.mark.parametrize("cheap", CHEAP, ids=str)
@pytest.mark.parametrize("full", ["right", LookupError("full")], ids=str)
@pytest.mark.parametrize(("cheap_s", "full_s"), [(1, 5), (5, 1), (3, 3)])
def test_every_order_of_success_and_failure(cheap, full, cheap_s, full_s):
    async def main():
        quick, sure = Way(cheap_s, cheap), Way(full_s, full)
        loop = asyncio.get_running_loop()
        started = loop.time()
        useful = cheap == "right"
        if useful or full == "right":
            assert await race_verified(quick, sure, good) == "right"
            ends = [s for s, ok in ((cheap_s, useful), (full_s, full == "right")) if ok]
            assert loop.time() - started == pytest.approx(min(ends))
        else:
            with pytest.raises(LookupError, match="full"):
                await race_verified(quick, sure, good)
            assert loop.time() - started == pytest.approx(max(cheap_s, full_s))
        assert "running" not in (quick.ended, sure.ended)
        # the usual way gives the same answer, only later
        if useful or full == "right":
            assert await baseline.race_verified(quick, sure, good) == "right"

    run(main())


def test_the_loser_has_finished_its_cleanup_when_the_result_arrives():
    async def main():
        for cheap_s, full_s in ((1, 5), (5, 1)):
            quick, sure = Way(cheap_s, "right", cleanup=2), Way(full_s, "right", cleanup=2)
            await race_verified(quick, sure, good)
            assert {quick.ended, sure.ended} == {"finished", "cancelled"}

    run(main())


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_caller_ends_both(times):
    async def main():
        quick, sure = Way(5, "right", cleanup=3), Way(9, "right", cleanup=3)
        caller = asyncio.create_task(race_verified(quick, sure, good))
        for _ in range(times):
            await asyncio.sleep(1)
            caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert (quick.ended, sure.ended) == ("cancelled", "cancelled")

    run(main())


def test_a_cancellation_during_the_cleanup_of_the_loser_is_not_lost():
    async def main():
        quick, sure = Way(1, "right"), Way(9, "right", cleanup=5)
        caller = asyncio.create_task(race_verified(quick, sure, good))
        await asyncio.sleep(3)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert sure.ended == "cancelled"

    run(main())


def test_ways_that_answer_without_waiting():
    async def main():
        async def at_once(value):
            return value

        for first, second in itertools.product(("right", "wrong"), ("right", "late")):
            result = await race_verified(
                lambda first=first: at_once(first), lambda second=second: at_once(second), good
            )
            assert result == (first if first == "right" else second)

    run(main())


def test_a_way_that_cancels_itself_counts_as_failed():
    async def main():
        async def gives_up():
            raise asyncio.CancelledError

        assert await race_verified(gives_up, Way(1, "right"), good) == "right"
        assert await race_verified(Way(1, "right"), gives_up, good) == "right"

    run(main())
