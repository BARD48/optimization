import asyncio

import pytest

from velopt.caching.unknown_id_refresh import KeysUnavailable, RotatingKeys, UnknownKey
from velopt.caching.unknown_id_refresh.baseline import EagerKeys, TimedKeys


class Source:
    def __init__(self):
        self.now = 0.0
        self.keys = {"a": 1}
        self.loads = 0
        self.running = 0
        self.error = None
        self.gate = asyncio.Event()
        self.gate.set()

    def clock(self):
        return self.now

    async def load(self):
        self.loads += 1
        self.running += 1
        try:
            keys = dict(self.keys)
            await self.gate.wait()
            if self.error:
                raise self.error
            return keys
        finally:
            self.running -= 1

    def rotating(self, **options):
        options = {"pause": 10, "retry_after": 2, "refresh_after": 50, "max_age": 100, **options}
        return RotatingKeys(self.load, clock=self.clock, **options)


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


def test_a_new_id_is_found_without_waiting_for_a_timer():
    async def scenario(source):
        async with source.rotating() as keys:
            timed = TimedKeys(source.load, max_age=50, clock=source.clock)
            assert await keys.get("a") == await timed.get("a") == 1
            source.keys, source.now = {"a": 1, "b": 2}, 20
            assert await keys.get("b") == 2
            with pytest.raises(UnknownKey):  # the usual way refuses a valid request
                await timed.get("b")
            assert await keys.get("a") == 1

    run(scenario)


def test_invented_ids_cause_a_bounded_number_of_loads():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            for number in range(400):
                source.now = number / 4  # 100 seconds
                with pytest.raises(UnknownKey):
                    await keys.get(f"invented {number}")
            assert source.loads == 10
            assert set(keys._keys) == {"a"}  # and they are not remembered

    run(scenario)


def test_the_error_says_when_it_makes_sense_to_ask_again():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            source.now, source.keys = 4, {"b": 2}
            with pytest.raises(UnknownKey) as caught:
                await keys.get("b")
            assert caught.value.retry_after == 6 and source.loads == 1
            assert "b" not in str(caught.value).split()  # the id came from outside
            source.now += caught.value.retry_after
            assert await keys.get("b") == 2

    run(scenario)


def test_unknown_ids_at_the_same_time_share_one_load():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            source.now, source.keys = 20, {"a": 1, "b": 2, "c": 3}
            source.gate.clear()
            callers = [asyncio.create_task(keys.get(name)) for name in "bcxb"]
            await settle()
            assert source.loads == 2
            assert await keys.get("a") == 1  # known ids do not wait
            source.gate.set()
            found = await asyncio.gather(*callers, return_exceptions=True)
            assert found[:2] + found[3:] == [2, 3, 2] and isinstance(found[2], UnknownKey)
            assert source.loads == 2

    run(scenario)


def test_the_first_callers_share_the_first_load():
    async def scenario(source):
        async with source.rotating() as keys:
            assert await asyncio.gather(*(keys.get("a") for _ in range(20))) == [1] * 20
            assert source.loads == 1

    run(scenario)


def test_a_cancelled_caller_does_not_stop_the_load():
    async def scenario(source):
        async with source.rotating() as keys:
            source.gate.clear()
            callers = [asyncio.create_task(keys.get("a")) for _ in range(2)]
            await settle()
            callers[0].cancel()
            await settle()
            source.gate.set()
            assert await callers[1] == 1 and callers[0].cancelled() and source.loads == 1

    run(scenario)


def test_a_failed_reload_keeps_the_old_set():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            source.now, source.error = 20, ConnectionError("down")
            with pytest.raises(UnknownKey) as caught:
                await keys.get("b")
            assert caught.value.retry_after == 2 and keys.last_error is source.error
            assert await keys.get("a") == 1
            source.error, source.keys = None, {"b": 2}
            with pytest.raises(UnknownKey):
                await keys.get("b")  # two seconds have not passed
            source.now = 22
            assert await keys.get("b") == 2 and keys.last_error is None and source.loads == 3

    run(scenario)


def test_removed_ids_disappear():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            source.keys = {"b": 2}
            source.now = 49
            assert await keys.get("a") == 1 and source.loads == 1
            source.now = 50
            assert await keys.get("a") == 1  # nobody waits for this load
            await settle()
            assert source.loads == 2
            source.now = 61
            with pytest.raises(UnknownKey):
                await keys.get("a")

    run(scenario)


def test_removed_ids_disappear_even_if_the_source_is_down():
    async def scenario(source):
        async with source.rotating() as keys:
            await keys.get("a")
            source.error, source.now = ConnectionError("down"), 99.9
            assert await keys.get("a") == 1
            await settle()
            source.now = 100
            for _ in range(3):
                with pytest.raises(KeysUnavailable) as caught:
                    await keys.get("a")
                assert caught.value.__cause__ is source.error
            assert source.loads == 2  # not one for each caller
            source.now, source.error = 102, None
            assert await keys.get("a") == 1

    run(scenario)


def test_a_first_load_that_fails_is_tried_again_soon():
    async def scenario(source):
        async with source.rotating() as keys:
            source.error = ConnectionError("down")
            for loads, source.now in ((1, 0), (1, 1.9), (2, 2)):
                with pytest.raises(KeysUnavailable):
                    await keys.get("a")
                assert source.loads == loads
            source.error, source.now = None, 4
            assert await keys.get("a") == 1

    run(scenario)


def test_the_age_counts_from_the_start_of_the_load():
    async def scenario(source):
        async with source.rotating() as keys:
            source.gate.clear()
            caller = asyncio.create_task(keys.get("a"))
            await settle()
            source.now = 100
            source.gate.set()
            with pytest.raises(KeysUnavailable):
                await caller

    run(scenario)


def test_a_load_that_hangs_ends_with_its_limit():
    async def scenario(source):
        async with source.rotating(load_timeout=0.01) as keys:
            source.gate.clear()
            with pytest.raises(KeysUnavailable) as caught:
                await keys.get("a")
            assert isinstance(caught.value.__cause__, TimeoutError) and source.running == 0

    run(scenario)


def test_the_held_set_is_a_copy():
    async def scenario(source):
        shared = {"a": 1}

        async def load():
            return shared

        async with RotatingKeys(load, clock=source.clock) as keys:
            assert await keys.get("a") == 1
            shared.clear()
            assert await keys.get("a") == 1

    run(scenario)


def test_closing_ends_a_running_load():
    async def scenario(source):
        keys = source.rotating()
        source.gate.clear()
        caller = asyncio.create_task(keys.get("a"))
        await settle()
        await keys.aclose()
        assert source.running == 0
        for attempt in (caller, keys.get("a")):
            with pytest.raises(RuntimeError, match="closed"):
                await attempt
        await keys.aclose()

    run(scenario)


def test_the_unlimited_way_loads_for_each_invented_id():
    async def scenario(source):
        keys = EagerKeys(source.load, clock=source.clock)
        assert await keys.get("a") == 1
        for number in range(50):
            with pytest.raises(UnknownKey):
                await keys.get(number)
        assert source.loads == 51

    run(scenario)


@pytest.mark.parametrize(
    "options",
    [
        {"pause": 0},
        {"pause": 60},
        {"refresh_after": 101},
        {"retry_after": 0},
        {"load_timeout": 0},
    ],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        RotatingKeys(None, **{"pause": 10, "refresh_after": 50, "max_age": 100, **options})
