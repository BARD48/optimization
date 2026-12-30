import asyncio
import gc
import threading
import weakref

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.abandoned_resources import LeaseWatch
from velopt.measurement.abandoned_resources.benchmark import Pool, _by_age, _watched


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def watched(pool, **options):
    watch = LeaseWatch(**{"grace": 0, **options})
    watch.instrument(pool)
    return watch


def run(main):
    return run_virtual(main, strict=True)


def test_two_paths_among_many_requests_are_two_causes_and_long_jobs_are_spared():
    found = _watched(2000)
    assert found.lost > 100 and found.reported == found.lost and found.lines == 2
    by_age = _by_age(2000)
    assert by_age.lost == found.lost and by_age.false_alarms == 3 and by_age.lines > 100


def test_the_causes_say_which_path():
    async def main():
        pool = Pool()
        watch = watched(pool, depth=2)
        watch.note_cancels()

        async def forget():
            await pool.acquire()

        async def cut():
            await pool.release(await pool.acquire())

        for _ in range(5):
            await asyncio.create_task(forget())
        task = asyncio.create_task(cut())
        await asyncio.sleep(0.005)
        task.cancel()
        await asyncio.wait({task})
        assert watch.check() == 6 and watch.check() == 0  # each once
        first, second = watch.causes()
        assert (first.count, first.state, first.lease) == (5, "ended without a cancel", ("taken",))
        assert first.taken_at[0].startswith("test_the_causes_say_which_path.<locals>.main.")
        assert "forget" in first.taken_at[0] and len(first.owners) == 3
        assert second.state == "cancel requested"
        assert second.lease == ("taken", "release cancelled")
        assert "main" in second.cancelled_at[0][0]
        watch.remove()

    run(main())


def test_nothing_is_reported_before_the_grace_time_or_while_the_owner_runs():
    async def main():
        pool, clock = Pool(), Clock()
        watch = watched(pool, grace=10, clock=clock)
        task = asyncio.create_task(pool.acquire())
        await asyncio.wait({task})

        async def holder():
            await pool.acquire()
            await asyncio.sleep(50)

        running = asyncio.create_task(holder())
        await asyncio.sleep(1)
        assert watch.check() == 0
        clock.now = 9.9
        assert watch.check() == 0
        clock.now = 10
        assert watch.check() == 1
        clock.now = 100
        assert watch.check() == 0
        await running
        assert watch.check() == 0  # seen as ended just now
        clock.now = 111
        assert watch.check() == 1

    run(main())


def test_ownership_handed_over_on_purpose_is_not_reported():
    async def main():
        pool = Pool()
        watch = watched(pool)

        async def open_one():
            return await pool.acquire()

        passed = await asyncio.create_task(open_one())
        cached = await asyncio.create_task(open_one())
        forgotten = await asyncio.create_task(open_one())

        async def use():
            watch.handed_over(passed, to=asyncio.current_task())
            await asyncio.sleep(1)

        user = asyncio.create_task(use())
        await asyncio.sleep(0)
        watch.handed_over(cached)
        assert watch.check() == 1
        await user
        assert watch.check() == 1  # its new owner ended without giving it back
        assert [cause.lease for cause in watch.causes()] == [("taken",), ("taken", "handed over")]
        assert forgotten in pool.busy

    run(main())


def test_a_failing_release_keeps_it_busy_and_the_error_passes_through():
    class Broken(Pool):
        async def release(self, connection):
            raise OSError("no reset")

    async def main():
        pool = Broken()
        watch = watched(pool)

        async def use():
            connection = await pool.acquire()
            with pytest.raises(OSError, match="no reset"):
                await pool.release(connection)

        await asyncio.create_task(use())
        assert watch.check() == 1
        assert watch.causes()[0].lease == ("taken", "release raised OSError")

    run(main())


class Item:
    pass


class OnePool:
    """One item, and a release that goes on after the item is free again."""

    def __init__(self):
        self.item, self.free = Item(), asyncio.Event()
        self.free.set()

    async def acquire(self):
        await self.free.wait()
        self.free.clear()
        return self.item

    async def release(self, item):
        self.free.set()
        await asyncio.sleep(1)


def test_a_late_return_of_release_does_not_free_the_next_lease():
    async def main():
        pool = OnePool()
        watch = watched(pool)

        async def first():
            await pool.release(await pool.acquire())

        async def second():
            await pool.acquire()  # and never gives it back

        await asyncio.gather(first(), second())
        await asyncio.sleep(0)
        assert watch.check() == 1

    run(main())


def test_the_watch_keeps_nothing_alive():
    class Plain:
        def acquire(self):
            return Item()

        def release(self, item):
            pass

    async def main():
        pool = Plain()
        watch = watched(pool)
        item = pool.acquire()
        item_ref = weakref.ref(item)

        async def nothing():
            pool.release(item)  # noqa: F821 (deleted below, after this has run)

        task = asyncio.create_task(nothing())
        await task
        task_ref = weakref.ref(task)
        del task, item
        await asyncio.sleep(0)  # the loop lets go of the finished task one turn later
        gc.collect()
        assert item_ref() is None and task_ref() is None and watch.followed == 0
        assert watch.causes() == ()

        async def drop():
            pool.acquire()

        await asyncio.create_task(drop())
        gc.collect()
        (cause,) = watch.causes()
        assert cause.state == "resource dropped while busy"

    run(main())


def test_threads_are_owners_too():
    class Plain:
        def __init__(self):
            self.items = []

        def acquire(self):
            self.items.append(Item())
            return self.items[-1]

        def release(self, item):
            self.items.remove(item)

    pool = Plain()
    watch = watched(pool)
    threads = [threading.Thread(target=pool.acquire) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    mine = pool.acquire()
    assert watch.check() == 4 and watch.followed == 5
    pool.release(mine)


def test_memory_is_bounded():
    class Plain:
        def __init__(self):
            self.items = []

        def acquire(self):
            self.items.append(Item())
            return self.items[-1]

        def release(self, item):
            pass

    pool = Plain()
    watch = watched(pool, max_resources=10, max_causes=2, history=3)

    def take():
        pool.acquire()

    def take_elsewhere():
        pool.acquire()

    def take_third():
        pool.acquire()

    for target in (take, take_elsewhere, take_third) * 5:
        thread = threading.Thread(target=target)
        thread.start()
        thread.join(5)
    assert watch.check() == 10
    assert watch.followed == 10 and watch.unwatched == 5
    assert len(watch.causes()) == 2 and watch.uncounted > 0
    assert all(len(cause.history) <= 3 for cause in watch.causes())


def test_things_without_weak_references_pass_through_unchanged():
    class Numbers:
        def acquire(self):
            return 7

        def release(self, number):
            return "back"

    pool = Numbers()
    watch = watched(pool)
    assert pool.acquire() == 7 and pool.release(number=7) == "back"
    assert watch.unwatched == 1 and watch.check() == 0


def test_removing_restores_the_pool_and_the_loop():
    async def main():
        loop = asyncio.get_running_loop()
        pool = Pool()
        with LeaseWatch(grace=0) as watch:
            watch.instrument(pool)
            watch.note_cancels()
            kept = pool.acquire
            assert loop.get_task_factory() is not None
            with pytest.raises(RuntimeError):
                LeaseWatch().note_cancels()
        assert "acquire" not in vars(pool) and "release" not in vars(pool)
        assert loop.get_task_factory() is None
        await kept()  # a reference taken meanwhile still works and records nothing
        assert watch.followed == 0

    run(main())


def test_watching_in_a_loop_and_wrong_options():
    async def main():
        pool = Pool()
        watch = watched(pool, clock=asyncio.get_running_loop().time)
        watching = asyncio.create_task(watch.watch(1))
        await asyncio.create_task(pool.acquire())
        await asyncio.sleep(2.5)
        watching.cancel()
        await asyncio.wait({watching})
        assert watch.causes()[0].count == 1
        with pytest.raises(ValueError):
            await watch.watch(0)

    run(main())
    for options in ({"grace": -1}, {"history": 0}, {"max_causes": 0}):
        with pytest.raises(ValueError):
            LeaseWatch(**options)
