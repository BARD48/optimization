import asyncio
import gc
import random
import threading

import pytest

from velopt.reliability.guarded_slots import Lease, NotAcquired, leased
from velopt.reliability.guarded_slots.benchmark import SUITE, Slots


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 5))


def test_every_release_runs_once_and_in_reverse_order():
    order = []
    with Lease(lambda: order.append("first")) as lease:
        lease.add(lambda: order.append("second"))
        assert order == [] and not lease.closed
    lease.close()
    assert order == ["second", "first"] and lease.closed


def test_many_threads_that_close_together_release_once():
    calls = []
    lease = Lease(*(lambda number=number: calls.append(number) for number in range(500)))
    barrier = threading.Barrier(8, timeout=5)

    def close():
        barrier.wait()
        lease.close()

    threads = [threading.Thread(target=close, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert sorted(calls) == list(range(500))


def test_what_is_added_too_late_is_given_back_at_once():
    lease, calls = Lease(), []
    lease.close()
    lease.add(lambda: calls.append(1))
    assert calls == [1]


def test_a_failing_release_does_not_stop_the_others():
    calls = []

    def bad(message):
        def release():
            raise OSError(message)

        return release

    one = Lease(lambda: calls.append("a"), bad("x"), lambda: calls.append("b"))
    with pytest.raises(OSError, match="x"):
        one.close()
    assert calls == ["b", "a"]
    with pytest.raises(ExceptionGroup) as caught:
        Lease(bad("x"), bad("y")).close()
    assert [str(error) for error in caught.value.exceptions] == ["y", "x"]


def test_the_first_error_wins_over_a_failing_release():
    with pytest.raises(ValueError, match="the cause") as caught, Lease(lambda: 1 / 0):
        raise ValueError("the cause")
    assert "ZeroDivisionError" in caught.value.__notes__[0]


def test_nothing_is_released_that_was_not_acquired():
    slots = threading.BoundedSemaphore(1)
    with leased(slots.acquire, slots.release):
        with pytest.raises(NotAcquired):
            leased(lambda: slots.acquire(blocking=False), slots.release)
        assert not slots.acquire(blocking=False)

    def broken():
        raise ConnectionError

    with pytest.raises(ConnectionError):
        leased(broken, slots.release)  # a bounded semaphore would complain about a second release
    assert slots.acquire(blocking=False)


def source(log, *, fails_at=None, size=4):
    try:
        for item in range(size):
            if item == fails_at:
                raise LookupError(item)
            yield item
    finally:
        log.append("source closed")


def open_stream(log, **options):
    with Lease(lambda: log.append("released")) as lease:
        return lease.stream(source(log, **options))


def test_a_stream_holds_the_lease_until_its_last_item():
    log = []
    stream = open_stream(log)
    assert next(stream) == 0 and log == []
    assert list(stream) == [1, 2, 3]
    assert log == ["source closed", "released"]
    assert list(stream) == []
    stream.close()
    assert log == ["source closed", "released"]


def test_a_stream_that_fails_or_is_closed_early_releases():
    log = []
    with pytest.raises(LookupError):
        list(open_stream(log, fails_at=2))
    assert log == ["source closed", "released"]
    log.clear()
    stream = open_stream(log)
    next(stream)
    stream.close()
    assert log == ["source closed", "released"]
    assert list(stream) == []


@pytest.mark.parametrize("drop", [True, False])
def test_a_stream_nobody_reads_releases_too(drop):
    log = []
    stream = open_stream(log)
    if drop:
        del stream
        gc.collect()
    else:
        stream.close()
    assert log == ["released"]  # the source never started, so it has nothing to close


def test_an_error_after_the_hand_over_still_releases():
    log = []
    with pytest.raises(KeyError), Lease(lambda: log.append("released")) as lease:
        stream = lease.stream([1, 2])
        raise KeyError
    assert log == ["released"]
    stream.close()
    assert log == ["released"]
    with pytest.raises(RuntimeError, match="over"):
        lease.stream([])


def test_items_that_cannot_be_read_do_not_keep_the_lease():
    log = []
    with pytest.raises(TypeError), Lease(lambda: log.append("released")) as lease:
        lease.stream(5)
    with pytest.raises(TypeError), Lease(lambda: log.append("released")) as lease:
        lease.astream([1])
    assert log == ["released", "released"]


async def asource(log, *, blocks=False):
    try:
        yield 0
        if blocks:
            await asyncio.Event().wait()
        yield 1
    finally:
        log.append("source closed")


def open_astream(log, **options):
    with Lease(lambda: log.append("released")) as lease:
        return lease.astream(asource(log, **options))


def test_an_async_stream_releases_at_its_end_on_close_and_when_dropped():
    async def main():
        log = []
        assert [item async for item in open_astream(log)] == [0, 1]
        assert log == ["source closed", "released"]
        log.clear()
        stream = open_astream(log)
        assert await anext(stream) == 0
        await stream.aclose()
        await stream.aclose()
        assert log == ["source closed", "released"]
        assert [item async for item in stream] == []
        log.clear()
        stream = open_astream(log)
        del stream
        gc.collect()
        assert log == ["released"]

    run(main())


def test_a_cancelled_async_stream_releases():
    async def main():
        log = []

        async def read():
            async for _ in open_astream(log, blocks=True):
                pass

        task = asyncio.create_task(read())
        for _ in range(5):
            await asyncio.sleep(0)
        assert log == [] and not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert log == ["source closed", "released"]

    run(main())


def test_counters_return_to_zero_under_random_failures_and_cancellation():
    pick = random.Random(7)

    async def main():
        slots, files = asyncio.Semaphore(5), Slots()
        inside, highest = 0, 0

        async def request(kind):
            nonlocal inside, highest
            await slots.acquire()
            with Lease(slots.release) as lease:
                files.acquire()
                lease.add(files.release)
                inside, highest = inside + 1, max(highest, inside + 1)
                try:
                    await asyncio.sleep(0)
                    if kind == "fails":
                        raise LookupError
                    stream = lease.astream(asource([]))
                finally:
                    inside -= 1
            if kind != "never read":
                async for _ in stream:
                    await asyncio.sleep(0)
                    if kind == "left early":
                        break

        kinds = ["fails", "never read", "left early", "read"]
        tasks = [asyncio.create_task(request(pick.choice(kinds))) for _ in range(300)]
        while not all(task.done() for task in tasks):
            pick.choice(tasks).cancel()
            await asyncio.sleep(0)
        results = await asyncio.gather(*tasks, return_exceptions=True)
        outcomes = {type(result) for result in results}
        assert outcomes == {type(None), LookupError, asyncio.CancelledError}
        del results, tasks  # their tracebacks hold the streams that were being read
        await asyncio.sleep(0)  # until then the event loop may hold what gather returned
        gc.collect()
        assert files.taken == 0 and slots._value == 5 and 1 < highest <= 5

    run(main())


def test_the_benchmark_shows_slots_that_the_usual_way_loses():
    requests = SUITE.datasets["small"]()
    usual, lease = (variant.run(requests) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, lease)
    assert usual.leaked > 0 and lease.leaked == 0
