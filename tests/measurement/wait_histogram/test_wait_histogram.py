import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.measurement.wait_histogram import (
    InstrumentedPool,
    PoolTimeout,
    WaitTimer,
    baseline,
)


def until(condition, limit=10.0):
    end = time.monotonic() + limit
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.001)


class HandClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_a_known_wait_is_found_and_told_apart_from_creating():
    clock, release = HandClock(), threading.Event()

    def create():
        clock.now += 7  # creating a member takes seven seconds
        return "member"

    pool = InstrumentedPool(create, 1, clock=clock)
    holding = threading.Event()

    def hold():
        with pool.member():
            holding.set()
            assert release.wait(10)

    def wait():
        with pool.member() as item:
            return item

    with ThreadPoolExecutor(2) as threads:
        first = threads.submit(hold)
        assert holding.wait(10)
        second = threads.submit(wait)
        until(lambda: pool.waits.summary().in_progress == 1)
        clock.now += 3  # and the second caller stands there for three
        release.set()
        assert second.result(10) == "member"
        first.result(10)
    waits, creations = pool.waits.summary(), pool.creations.summary()
    assert (waits.count, waits.total, waits.longest) == (2, 3.0, 3.0)
    assert (creations.count, creations.total) == (1, 7.0)
    assert waits.in_progress == 0


def test_an_acquisition_without_a_wait_is_counted_as_zero():
    pool = InstrumentedPool(object, 1, clock=HandClock())
    for _ in range(5):
        with pool.member():
            pass
    waits = pool.waits.summary()
    assert (waits.count, waits.total, waits.mean) == (5, 0.0, 0.0)
    assert waits.buckets[0] == (0.0001, 5)
    assert pool.creations.summary().count == 1


def test_never_more_members_than_the_size_and_none_lent_twice():
    made, inside, most, lock = [], set(), [], threading.Lock()

    def create():
        with lock:
            made.append(len(made))
            return made[-1]

    pool, start = InstrumentedPool(create, 3), threading.Barrier(8)

    def work():
        start.wait(10)
        for _ in range(100):
            with pool.member() as item:
                with lock:
                    assert item not in inside
                    inside.add(item)
                    most.append(len(inside))
                with lock:
                    inside.remove(item)

    with ThreadPoolExecutor(8) as threads:
        for future in [threads.submit(work) for _ in range(8)]:
            future.result(20)
    assert len(made) <= 3 and max(most) <= 3
    waits = pool.waits.summary()
    assert waits.count == 800 and waits.in_progress == 0
    assert sum(count for _, count in waits.buckets) == 800


def test_a_timeout_is_an_error_and_is_recorded():
    pool = InstrumentedPool(object, 1)
    with (
        pool.member(),
        pytest.raises(PoolTimeout, match="was free within"),
        pool.member(timeout=0.02),
    ):
        pass
    waits = pool.waits.summary()
    assert waits.count == 2 and waits.longest >= 0.01 and waits.in_progress == 0
    with pool.member(timeout=0):  # the member came back, and zero means "only if free"
        pass


def test_a_failed_creation_gives_its_place_back():
    answers = iter([OSError("refused"), "member"])

    def create():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    pool = InstrumentedPool(create, 1)
    with pytest.raises(OSError, match="refused"), pool.member():
        pass
    with pool.member(timeout=1) as item:
        assert item == "member"
    assert pool.creations.summary().count == 2


def test_an_error_in_the_block_returns_the_member():
    pool = InstrumentedPool(object, 1)
    with pytest.raises(KeyError), pool.member() as first:
        raise KeyError("x")
    with pool.member(timeout=1) as second:
        assert second is first


def test_a_slow_creation_does_not_hold_up_the_others():
    slow, entered = threading.Event(), threading.Event()
    calls = []

    def create():
        calls.append(1)
        if len(calls) == 2:
            entered.set()
            assert slow.wait(10)
        return len(calls)

    pool = InstrumentedPool(create, 2)
    with ThreadPoolExecutor(2) as threads:
        with pool.member():
            pending = threads.submit(lambda: pool.member().__enter__())
            assert entered.wait(10)
        with pool.member(timeout=5) as item:  # the first member is free again
            assert item == 1
        slow.set()
        assert pending.result(10) == 2


def test_the_timer_sorts_waits_into_its_bounds():
    timer = WaitTimer(bounds=(1.0, 2.0))
    for seconds in (0.0, 1.0, 1.5, 2.0, 9.0, -1.0):
        timer.record(seconds)
    seen = timer.summary()
    assert seen.buckets == ((1.0, 3), (2.0, 2), (math.inf, 1))
    assert seen.total == 13.5 and seen.longest == 9.0
    assert WaitTimer().summary().mean is None


def test_the_timer_records_a_step_that_fails():
    clock = HandClock()
    timer = WaitTimer(clock=clock)
    with pytest.raises(KeyError), timer.waiting():
        assert timer.summary().in_progress == 1
        clock.now += 2
        raise KeyError("x")
    assert timer.summary().total == 2 and timer.summary().in_progress == 0


def test_wrong_arguments_are_refused():
    with pytest.raises(ValueError, match="size"):
        InstrumentedPool(object, 0)
    for bounds in ((), (2.0, 1.0), (1.0, 1.0)):
        with pytest.raises(ValueError, match="bounds"):
            WaitTimer(bounds=bounds)


def test_the_plain_pool_behaves_the_same_towards_its_callers():
    pool = baseline.Pool(object, 1)
    with pool.member() as first, pytest.raises(PoolTimeout), pool.member(timeout=0.01):
        pass
    with pool.member() as second:
        assert second is first
