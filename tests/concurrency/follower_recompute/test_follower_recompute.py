import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.follower_recompute import baseline, guarded_shared


def run(main):
    return run_virtual(main, strict=True)


class Work:
    """Counts its calls and makes sure that equal ones never overlap."""

    def __init__(self, seconds=1.0, cleanup=0.0):
        self.seconds, self.cleanup = seconds, cleanup
        self.calls, self.running = [], set()

    async def __call__(self, key):
        assert key not in self.running
        self.running.add(key)
        self.calls.append(key)
        try:
            await asyncio.sleep(self.seconds)
        except asyncio.CancelledError:
            await asyncio.sleep(self.cleanup)
            raise
        finally:
            self.running.discard(key)
        return key, len(self.calls)


def start(function, *args):
    async def call():
        return await function(*args)

    return asyncio.create_task(call())


def test_equal_calls_share_and_different_ones_do_not():
    async def main():
        work = Work()
        load = guarded_shared(lambda key: work(key))
        results = await asyncio.gather(*(load(key) for key in "aabab"))
        assert sorted(work.calls) == ["a", "b"]
        assert results[0] is results[1] is results[3] and results[2] is results[4]
        await load("a")
        assert len(work.calls) == 3  # nothing is kept

    run(main())


def test_followers_survive_the_leader_and_one_of_them_takes_over():
    async def main(decorator):
        work = Work(cleanup=0.5)
        load = decorator(lambda key: work(key))
        callers = [start(load, "a") for _ in range(5)]
        await asyncio.sleep(0.6)
        callers[0].cancel()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert callers[0].cancelled()
        return results[1:], len(work.calls)

    assert run(main(guarded_shared)) == ([("a", 2)] * 4, 2)
    usual, _ = run(main(baseline.shared_await))
    assert all(isinstance(result, asyncio.CancelledError) for result in usual)


def test_a_row_of_cancelled_leaders():
    async def main():
        work = Work()
        load = guarded_shared(lambda key: work(key))
        callers = [start(load, "a") for _ in range(6)]
        for caller in callers[:5]:
            await asyncio.sleep(0.5)
            caller.cancel()
        assert await callers[5] == ("a", 6)
        assert all(caller.cancelled() for caller in callers[:5])

    run(main())


def test_a_cancelled_follower_harms_nobody():
    async def main():
        work = Work()
        load = guarded_shared(lambda key: work(key))
        callers = [start(load, "a") for _ in range(4)]
        await asyncio.sleep(0.5)
        callers[2].cancel()
        results = await asyncio.gather(*callers, return_exceptions=True)
        assert callers[2].cancelled() and len(work.calls) == 1
        assert [results[n] for n in (0, 1, 3)] == [("a", 1)] * 3

    run(main())


def test_errors_are_shared_and_not_remembered():
    async def main():
        calls = 0

        @guarded_shared
        async def broken():
            nonlocal calls
            calls += 1
            await asyncio.sleep(1)
            raise ConnectionError("away")

        results = await asyncio.gather(*(broken() for _ in range(3)), return_exceptions=True)
        assert [type(result) for result in results] == [ConnectionError] * 3 and calls == 1
        with pytest.raises(ConnectionError):
            await broken()  # alone, and its error is not reported as unseen
        assert calls == 2

    run(main())


def test_a_function_that_cancels_itself_lets_everybody_try_once():
    async def main():
        calls = 0

        @guarded_shared
        async def gives_up():
            nonlocal calls
            calls += 1
            await asyncio.sleep(1)
            raise asyncio.CancelledError

        results = await asyncio.gather(*(gives_up() for _ in range(3)), return_exceptions=True)
        assert all(isinstance(result, asyncio.CancelledError) for result in results) and calls == 3

    run(main())


@pytest.mark.parametrize("seed", range(6))
def test_random_cancellations_let_nobody_down(seed):
    async def main():
        pick, work = random.Random(seed), Work(cleanup=0.2)
        load = guarded_shared(lambda key: work(key))
        callers, cancelled = [], set()
        for _ in range(200):
            callers.append((key := pick.choice("abc"), start(load, key)))
            await asyncio.sleep(pick.choice((0, 0, 0.1, 0.4)))
            if pick.random() < 0.3:
                _, victim = pick.choice(callers)
                if victim.cancel():
                    cancelled.add(victim)
        await asyncio.wait([task for _, task in callers])
        for key, task in callers:
            if task not in cancelled:
                assert task.result()[0] == key
        assert not work.running and len(work.calls) < 200
        table = next(
            cell.cell_contents for cell in load.__closure__ if isinstance(cell.cell_contents, dict)
        )
        assert table == {}

    run(main())


def test_the_name_and_the_docstring_stay():
    @guarded_shared
    async def load(key):
        """Loads."""

    assert (load.__name__, load.__doc__) == ("load", "Loads.")
