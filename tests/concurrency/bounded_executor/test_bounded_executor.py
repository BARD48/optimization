import gc
import random
import threading
import time
import weakref
from concurrent.futures import CancelledError, wait

import pytest

from velopt.concurrency.bounded_executor import BoundedExecutor, Busy
from velopt.concurrency.bounded_executor.baseline import PlainExecutor

LIMIT = 5  # seconds nothing here may take


class Gate:
    """A job that says when it started and ends when it is told to."""

    def __init__(self):
        self.started = threading.Event()
        self.open = threading.Event()

    def __call__(self, result=None):
        self.started.set()
        assert self.open.wait(LIMIT)
        return result


def in_thread(call):
    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    return thread


def test_results_are_those_of_the_plain_pool():
    values = [random.Random(1).randrange(1000) for _ in range(500)]
    with PlainExecutor(3) as plain, BoundedExecutor(3, 5) as bounded:
        assert list(bounded.map(pow, values, [2] * 500)) == list(plain.map(pow, values, [2] * 500))
        futures = [bounded.submit(divmod, value, 7) for value in values]
        assert [future.result(LIMIT) for future in futures] == [divmod(v, 7) for v in values]
    assert 0 < bounded.peak_waiting <= 5


def test_running_and_waiting_never_exceed_their_limits():
    lock, running, most, admitted, seen = threading.Lock(), 0, 0, 0, 0

    def job():
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0)
        with lock:
            running -= 1

    def feed(pool):
        nonlocal admitted
        for _ in range(100):
            pool.submit(job)
            with lock:
                admitted += 1

    with BoundedExecutor(3, 2) as pool:
        feeders = [in_thread(lambda: feed(pool)) for _ in range(6)]
        for feeder in feeders:
            feeder.join(LIMIT)
            assert not feeder.is_alive()
        seen = pool.peak_waiting
    assert admitted == 600
    assert most <= 3
    assert seen <= 2


def test_a_full_pool_refuses_and_recovers():
    gate = Gate()
    with BoundedExecutor(1, 1, timeout=0) as pool:
        first = pool.submit(gate, "first")
        assert gate.started.wait(LIMIT)
        second = pool.submit(str, "second")
        with pytest.raises(Busy, match="1 jobs run and 1 wait"):
            pool.submit(str, "third")
        gate.open.set()
        assert (first.result(LIMIT), second.result(LIMIT)) == ("first", "second")
        assert pool.submit(str, "again").result(LIMIT) == "again"
        assert pool.peak_waiting == 1


def test_a_short_timeout_ends_in_busy():
    gate = Gate()
    with BoundedExecutor(1, timeout=0.01) as pool:
        pool.submit(gate)
        with pytest.raises(Busy):
            pool.submit(str)
        gate.open.set()


def test_a_blocked_submit_goes_on_when_a_place_is_freed():
    gate, futures = Gate(), []
    with BoundedExecutor(1) as pool:
        pool.submit(gate)
        blocked = in_thread(lambda: futures.append(pool.submit(str, "late")))
        assert gate.started.wait(LIMIT)
        assert not futures
        gate.open.set()
        blocked.join(LIMIT)
        assert futures[0].result(LIMIT) == "late"


@pytest.mark.parametrize("error", [ValueError("bad"), SystemExit(3)])
def test_a_failure_reaches_the_caller_and_frees_the_place(error):
    def fail():
        raise error

    with BoundedExecutor(1, timeout=0) as pool:
        for _ in range(5):
            with pytest.raises(type(error)):
                pool.submit(fail).result(LIMIT)
        assert pool.submit(str, "fine").result(LIMIT) == "fine"


def test_cancelling_a_waiting_job_frees_its_place_at_once():
    gate, ran = Gate(), []
    with BoundedExecutor(1, 1, timeout=0) as pool:
        pool.submit(gate)
        assert gate.started.wait(LIMIT)
        for number in range(1000):  # far more than there are places: nothing may pile up
            assert pool.submit(ran.append, number).cancel()
        last = pool.submit(ran.append, "last")
        assert len(pool._waiting) == 1
        gate.open.set()
        last.result(LIMIT)
    assert ran == ["last"]


def test_cancelling_races_with_starting_without_losing_a_place():
    with BoundedExecutor(2, 2) as pool:
        for _ in range(300):
            futures = [pool.submit(time.sleep, 0) for _ in range(4)]
            for future in futures:
                future.cancel()
            assert not wait(futures, LIMIT).not_done
        assert (len(pool._waiting), pool._running) == (0, 0)
        assert list(pool.map(str, range(10))) == [str(n) for n in range(10)]


def test_a_result_that_was_seen_means_a_free_place():
    with BoundedExecutor(1, timeout=0) as pool:
        for number in range(500):
            assert pool.submit(abs, number).result(LIMIT) == number


def test_map_reads_its_input_only_as_far_as_it_may():
    read = []

    def numbers():
        for number in range(1000):
            read.append(number)
            yield number

    with BoundedExecutor(2, 3) as pool:
        results = pool.map(str, numbers())
        assert read == []
        for taken in range(1, 50):
            assert next(results) == str(taken - 1)
            assert len(read) <= taken + 5
        results.close()
    assert len(read) < 60


def test_map_with_nothing_with_one_and_with_uneven_inputs():
    with BoundedExecutor(2) as pool:
        assert list(pool.map(str, [])) == []
        assert list(pool.map(str, [7])) == ["7"]
        assert list(pool.map(pow, [2, 3, 4], [2, 2])) == [4, 9]


def test_map_raises_the_failure_in_its_place_and_cancels_what_waits():
    gate, ran = Gate(), []

    def job(number):
        if number == 0:
            return 0
        if number == 1:
            raise ValueError("one")
        ran.append(number)
        return number

    with BoundedExecutor(1, 3) as pool:
        results = pool.map(job, range(100))
        assert next(results) == 0
        with pytest.raises(ValueError, match="one"):
            next(results)
        gate.open.set()
    assert max(ran, default=0) <= 5


def test_map_gives_up_after_its_timeout_and_leaves_no_work():
    gate, ran = Gate(), []
    with BoundedExecutor(1, 2) as pool:
        pool.submit(gate)
        assert gate.started.wait(LIMIT)
        with pytest.raises(TimeoutError):
            list(pool.map(ran.append, [1, 2, 3], timeout=0.01))
        gate.open.set()
    assert ran == []


def test_shutdown_runs_what_was_accepted_and_refuses_the_rest():
    gate, ran, refused = Gate(), [], []
    pool = BoundedExecutor(1, 1)
    pool.submit(gate)
    accepted = pool.submit(ran.append, 1)
    assert gate.started.wait(LIMIT)

    def late():
        try:
            pool.submit(ran.append, 2)
        except RuntimeError as error:
            refused.append(error)

    blocked = in_thread(late)
    pool.shutdown(wait=False)
    blocked.join(LIMIT)
    assert "shutdown" in str(refused[0])
    gate.open.set()
    pool.shutdown()
    assert accepted.done() and ran == [1]
    with pytest.raises(RuntimeError):
        pool.submit(str)


def test_shutdown_can_cancel_what_waits():
    gate = Gate()
    pool = BoundedExecutor(1, 2)
    first = pool.submit(gate, "kept")
    assert gate.started.wait(LIMIT)
    waiting = [pool.submit(str) for _ in range(2)]
    pool.shutdown(wait=False, cancel_futures=True)
    gate.open.set()
    pool.shutdown()
    assert first.result(0) == "kept"
    for future in waiting:
        with pytest.raises(CancelledError):
            future.result(0)


def test_no_thread_and_no_data_is_left_behind():
    class Data:
        pass

    before = threading.active_count()
    data = Data()
    gone = weakref.ref(data)
    pool = BoundedExecutor(2, 2)
    pool.submit(id, data).result(LIMIT)
    del data
    gc.collect()
    for _ in range(4):
        pool.submit(int).result(LIMIT)
    assert gone() is None
    pool.shutdown()
    assert threading.active_count() == before


@pytest.mark.parametrize(
    ("arguments", "options"), [((0,), {}), ((1, -1), {}), ((1, 1), {"timeout": -1})]
)
def test_wrong_limits_are_refused(arguments, options):
    with pytest.raises(ValueError, match="must"):
        BoundedExecutor(*arguments, **options)
