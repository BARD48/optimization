import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.bulkheads import Bulkheads, TooManyDependencies


def run(main):
    return run_virtual(main, strict=True)


async def hold(limits, dependency, seconds=1000, ready=None):
    async with limits.slot(dependency, ready=ready):
        await asyncio.sleep(seconds)


async def end(*tasks):
    for task in tasks:
        task.cancel()
    await asyncio.wait(tasks)


def test_a_hanging_dependency_leaves_slots_for_the_others():
    async def main():
        limits = Bulkheads(5, share=3)
        hanging = [asyncio.create_task(hold(limits, "sick")) for _ in range(50)]
        await asyncio.sleep(1)
        assert limits.in_use() == {"sick": (3, 47)} and limits.running == 3
        async with asyncio.timeout(1):
            await asyncio.gather(*(hold(limits, "healthy", 0.1) for _ in range(10)))
        assert limits.in_use() == {"sick": (3, 47)}
        await end(*hanging)
        assert limits.in_use() == {} and limits.running == 0

    run(main())


def test_the_total_holds_when_all_dependencies_are_busy():
    async def main():
        limits, pick, peaks = Bulkheads(6, share=3, shares={"a": 5, "b": 1}), random.Random(2), {}
        running = dict.fromkeys("abcd", 0)

        async def call(name):
            await asyncio.sleep(pick.random() * 20)
            async with limits.slot(name):
                running[name] += 1
                peaks[name] = max(peaks.get(name, 0), running[name])
                peaks["all"] = max(peaks.get("all", 0), sum(running.values()))
                assert limits.running == sum(running.values())
                await asyncio.sleep(pick.random())
                running[name] -= 1

        await asyncio.gather(*(call(pick.choice("abcd")) for _ in range(600)))
        assert peaks == {"a": 5, "b": 1, "c": 3, "d": 3, "all": 6}

    run(main())


def test_waiting_for_the_own_quota_holds_no_shared_slot():
    async def main():
        limits, quota = Bulkheads(3, share=2), asyncio.Event()
        exhausted = [asyncio.create_task(hold(limits, "x", 1, quota.wait)) for _ in range(5)]
        others = [asyncio.create_task(hold(limits, name)) for name in ("a", "b", "c")]
        await asyncio.sleep(1)
        assert limits.running == 3 and limits.in_use()["x"] == (0, 5)
        quota.set()
        await asyncio.sleep(1)
        assert limits.in_use()["x"] == (0, 5)  # ready now, and in line for a shared slot
        await end(others[0])
        await asyncio.sleep(0.5)
        assert limits.in_use()["x"] == (1, 4)
        await asyncio.gather(*exhausted)
        await end(*others[1:])
        assert limits.in_use() == {}

    run(main())


def test_first_come_first_served_for_one_dependency():
    async def main():
        limits, order = Bulkheads(4, share=1), []

        async def call(number):
            async with limits.slot("a"):
                order.append(number)
                await asyncio.sleep(1)

        await asyncio.gather(*(call(number) for number in range(20)))
        assert order == list(range(20))

    run(main())


@pytest.mark.parametrize("point", ["own slot", "quota", "shared slot", "call"])
@pytest.mark.parametrize("how", ["cancelled", "timed out"])
def test_leaving_at_any_point_leaks_nothing(point, how):
    async def main():
        limits, never = Bulkheads(2, share=1), asyncio.Event()
        blockers = {
            "own slot": ["x"],
            "shared slot": ["a", "b"],
        }.get(point, [])
        others = [asyncio.create_task(hold(limits, name)) for name in blockers]
        await asyncio.sleep(0)
        ready = never.wait if point == "quota" else None

        async def call():
            async with asyncio.timeout(5 if how == "timed out" else None):
                await hold(limits, "x", ready=ready)

        task = asyncio.create_task(call())
        await asyncio.sleep(1)
        running, waiting = limits.in_use()["x"]
        assert running + waiting == (2 if point == "own slot" else 1)
        assert (running == 1) == (point in ("call", "own slot"))
        if how == "cancelled":
            task.cancel()
        await asyncio.wait([task])
        assert task.cancelled() or isinstance(task.exception(), TimeoutError)
        if others:
            await end(*others)
        assert limits.in_use() == {}
        async with asyncio.timeout(3):  # everything is free again
            await asyncio.gather(*(hold(limits, name, 1) for name in "xyxy"))

    run(main())


def test_errors_of_the_call_and_of_the_quota_give_the_slots_back():
    async def main():
        limits = Bulkheads(1, share=1)

        async def broken():
            raise OSError("no quota service")

        for _ in range(3):
            with pytest.raises(OSError, match="no quota"):
                await hold(limits, "a", ready=broken)
            with pytest.raises(KeyError):
                async with limits.slot("a"):
                    raise KeyError
        assert limits.in_use() == {}

    run(main())


def test_random_cancellations_lose_no_slot():
    async def main():
        limits, pick = Bulkheads(4, share=2), random.Random(8)
        tasks = [
            asyncio.create_task(
                hold(limits, pick.choice("abc"), pick.random(), lambda: asyncio.sleep(0.1))
            )
            for _ in range(300)
        ]
        while not all(task.done() for task in tasks):
            pick.choice(tasks).cancel()
            assert limits.running <= 4
            assert all(running <= 2 for running, _ in limits.in_use().values())
            await asyncio.sleep(pick.random() / 5)
        assert limits.in_use() == {}
        peak = 0

        async def probe(name):
            nonlocal peak
            async with limits.slot(name):
                peak = max(peak, limits.running)
                await asyncio.sleep(1)

        async with asyncio.timeout(2.5):
            await asyncio.gather(*(probe(name) for name in "aabbaabb"))
        assert peak == 4

    run(main())


def test_the_number_of_dependencies_is_bounded_and_unused_ones_are_forgotten():
    async def main():
        limits = Bulkheads(10, share=1, max_dependencies=2)
        tasks = [asyncio.create_task(hold(limits, name)) for name in "ab"]
        await asyncio.sleep(0)
        with pytest.raises(TooManyDependencies, match="2"):
            await hold(limits, "c")
        await end(tasks[0])
        await hold(limits, "c", 0)
        for number in range(1000):
            await hold(limits, number, 0)
        assert list(limits.in_use()) == ["b"]
        await end(tasks[1])

    run(main())


@pytest.mark.parametrize(
    "wrong",
    [
        {"total": 0, "share": 1},
        {"total": 4, "share": 0},
        {"total": 4, "share": 5},
        {"total": 4, "share": 2, "shares": {"a": 0}},
        {"total": 4, "share": 2, "max_dependencies": 0},
    ],
)
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError, match="must be"):
        Bulkheads(wrong.pop("total"), **wrong)
