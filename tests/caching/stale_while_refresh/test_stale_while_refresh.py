import asyncio

import pytest

from velopt.caching.stale_while_refresh import RefreshingValue
from velopt.caching.stale_while_refresh.baseline import ExpiringValue


class Source:
    """A clock, and a load that can be held or made to fail. Each load reads ``state``."""

    def __init__(self):
        self.now = 0.0
        self.state = "a"
        self.loads = 0
        self.running = 0
        self.most_running = 0
        self.error = None
        self.gate = asyncio.Event()
        self.gate.set()

    def clock(self):
        return self.now

    async def load(self):
        self.loads += 1
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            seen = self.state
            await self.gate.wait()
            if self.error:
                raise self.error
            return seen
        finally:
            self.running -= 1

    def value(self, **options):
        options = {"fresh_for": 10, "max_age": 30, "retry_after": 0, **options}
        return RefreshingValue(self.load, clock=self.clock, **options)


async def settle():
    for _ in range(6):
        await asyncio.sleep(0)


def run(scenario):
    problems = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
        await asyncio.wait_for(scenario(Source()), 5)
        await settle()
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())
    assert problems == []


def test_the_three_phases_of_an_age():
    async def scenario(source):
        async with source.value() as value:
            assert await value.get() == "a" and source.loads == 1
            source.state = "b"
            source.now = 9.9
            assert await value.get() == "a" and source.loads == 1
            source.now = 10
            source.gate.clear()
            assert [await value.get() for _ in range(5)] == ["a"] * 5  # old, and at once
            await settle()
            assert source.loads == 2
            source.gate.set()
            await settle()
            assert await value.get() == "b" and source.loads == 2

    run(scenario)


def test_past_the_hard_limit_callers_wait_for_one_load():
    async def scenario(source):
        async with source.value() as value:
            await value.get()
            source.state, source.now = "b", 30
            source.gate.clear()
            callers = [asyncio.create_task(value.get()) for _ in range(8)]
            await settle()
            assert not any(caller.done() for caller in callers)
            source.gate.set()
            assert await asyncio.gather(*callers) == ["b"] * 8
            assert source.loads == 2 and source.most_running == 1

    run(scenario)


def test_the_age_counts_from_the_start_of_the_load():
    async def scenario(source):
        async with source.value() as value:
            source.gate.clear()
            first = asyncio.create_task(value.get())
            await settle()
            source.now = 40  # the load takes longer than the hard limit
            source.state = "b"
            source.gate.set()
            assert await first == "a"
            assert await value.get() == "b"

    run(scenario)


def test_a_failed_refresh_keeps_the_old_value_until_the_hard_limit():
    async def scenario(source):
        async with source.value() as value:
            await value.get()
            source.error = ConnectionError("down")
            source.now = 15
            assert await value.get() == "a"
            await settle()
            assert value.last_error is source.error
            source.now = 29.9
            assert await value.get() == "a"
            source.now = 30
            with pytest.raises(ConnectionError, match="down"):
                await value.get()
            source.error, source.state = None, "b"
            assert await value.get() == "b"
            assert value.last_error is None

    run(scenario)


def test_the_first_load_may_fail_and_is_tried_again():
    async def scenario(source):
        async with source.value(retry_after=100) as value:
            source.error = ConnectionError("down")
            for _ in range(2):
                with pytest.raises(ConnectionError):
                    await value.get()
            source.error = None
            assert await value.get() == "a" and source.loads == 3

    run(scenario)


def test_background_attempts_pause_after_a_failure():
    async def scenario(source):
        async with source.value(retry_after=5) as value:
            await value.get()
            source.error, source.now = ConnectionError("down"), 12
            for moment, loads in ((12, 2), (13, 2), (16.9, 2), (17, 3), (18, 3)):
                source.now = moment
                assert await value.get() == "a"
                await settle()
                assert source.loads == loads

    run(scenario)


def test_refresh_does_not_trust_a_load_that_began_earlier():
    async def scenario(source):
        async with source.value() as value:
            await value.get()
            source.now = 10
            source.gate.clear()
            await value.get()  # starts a background load that reads "a"
            await settle()
            source.state = "b"
            asked = [asyncio.create_task(value.refresh()) for _ in range(3)]
            await settle()
            assert source.loads == 2
            source.gate.set()
            assert await asyncio.gather(*asked) == ["b"] * 3
            assert source.loads == 3 and source.most_running == 1
            assert await value.get() == "b"

    run(scenario)


def test_refresh_loads_even_a_fresh_value_and_reports_failure():
    async def scenario(source):
        async with source.value() as value:
            await value.get()
            source.state = "b"
            assert await value.refresh() == "b"
            source.error = ConnectionError("down")
            with pytest.raises(ConnectionError):
                await value.refresh()
            assert await value.get() == "b"

    run(scenario)


def test_a_cancelled_caller_does_not_stop_the_load():
    async def scenario(source):
        async with source.value() as value:
            source.gate.clear()
            callers = [asyncio.create_task(value.get()) for _ in range(3)]
            await settle()
            callers[0].cancel()
            await settle()
            assert callers[0].cancelled() and source.running == 1
            source.gate.set()
            assert await asyncio.gather(*callers[1:]) == ["a", "a"]
            assert source.loads == 1

    run(scenario)


def test_closing_ends_a_running_load_and_its_callers():
    async def scenario(source):
        value = source.value()
        source.gate.clear()
        caller = asyncio.create_task(value.get())
        refresher = asyncio.create_task(value.refresh())
        await settle()
        await value.aclose()
        assert source.running == 0
        for task in (caller, refresher):
            with pytest.raises(RuntimeError, match="closed"):
                await task
        for method in (value.get, value.refresh):
            with pytest.raises(RuntimeError, match="closed"):
                await method()
        await value.aclose()
        assert source.loads == 1

    run(scenario)


def test_none_is_a_value():
    async def scenario(source):
        source.state = None
        async with source.value() as value:
            assert await value.get() is None
            assert await value.get() is None
            assert source.loads == 1

    run(scenario)


@pytest.mark.parametrize(
    "options",
    [
        {"fresh_for": 2, "max_age": 1},
        {"fresh_for": -1, "max_age": 1},
        {"fresh_for": float("nan"), "max_age": 1},
        {"fresh_for": 1, "max_age": 2, "retry_after": -1},
    ],
)
def test_wrong_ages_are_refused(options):
    with pytest.raises(ValueError, match=r"needed|negative"):
        RefreshingValue(lambda: None, **options)


def test_the_usual_way_makes_callers_wait_at_every_expiry():
    async def scenario(source):
        value = ExpiringValue(source.load, max_age=30, clock=source.clock)
        assert await value.get() == "a"
        source.now = 30
        source.gate.clear()
        callers = [asyncio.create_task(value.get()) for _ in range(4)]
        await settle()
        assert not any(caller.done() for caller in callers)
        source.gate.set()
        assert await asyncio.gather(*callers) == ["a"] * 4
        assert source.loads == 2

    run(scenario)
