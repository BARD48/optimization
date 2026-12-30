import random
import sys
import threading
import zlib
from array import array

import pytest

from velopt.bench.data import vector_answer
from velopt.native import native_function
from velopt.native.parallel_batches import BatchError, baseline, map_batches, optimized
from velopt.vectors import vectors_to_text


@pytest.fixture(autouse=True)
def no_thread_is_left():
    before = set(threading.enumerate())
    yield
    assert set(threading.enumerate()) <= before


def negative(batch):
    return -batch


def test_answers_come_in_the_order_of_the_batches():
    released = [threading.Event() for _ in range(4)]

    def backwards(batch):  # each batch waits until the next one is done
        if batch < 3:
            assert released[batch + 1].wait(10)
        released[batch].set()
        return batch * 10

    assert map_batches(backwards, negative, range(4), workers=4) == [0, 10, 20, 30]


def test_declined_batches_go_to_python_in_the_calling_thread():
    callers = []

    def python(batch):
        callers.append(threading.current_thread())
        return -batch

    def native(batch):
        return batch if batch % 3 else None

    assert map_batches(native, python, range(1, 8), workers=3) == [1, 2, -3, 4, 5, -6, 7]
    assert callers == [threading.current_thread()] * 2


def test_an_answer_that_is_false_is_an_answer():
    assert map_batches(lambda batch: batch * 0, negative, [1, 2], workers=2) == [0, 0]


@pytest.mark.parametrize("arguments", [(None, 4), (None, None), (negative, 1)])
def test_without_a_native_function_or_with_one_worker_no_thread_is_used(arguments):
    native, workers = arguments
    threads = set()

    def python(batch):
        threads.add(threading.current_thread())
        return -batch

    chosen = python if native else None
    assert map_batches(chosen, python, range(5), workers=workers) == [0, -1, -2, -3, -4]
    assert threads == {threading.current_thread()}


@pytest.mark.parametrize("workers", [2, 3])
def test_the_number_of_threads_is_bounded(workers):
    lock, running, most = threading.Lock(), 0, 0
    full = threading.Barrier(workers, timeout=10)

    def native(batch):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        full.wait()  # passes only when this many threads are here at the same time
        with lock:
            running -= 1
        return batch

    assert map_batches(native, negative, range(workers * 4), workers=workers) == list(
        range(workers * 4)
    )
    assert most == workers


def test_no_more_threads_than_batches(monkeypatch):
    sizes = []
    original = optimized.ThreadPoolExecutor

    def pool(threads, **options):
        sizes.append(threads)
        return original(threads, **options)

    monkeypatch.setattr(optimized, "ThreadPoolExecutor", pool)
    map_batches(abs, negative, range(3), workers=50)
    map_batches(abs, negative, range(2))
    assert sizes[0] == 3 and all(size <= 2 for size in sizes[1:])


@pytest.mark.parametrize("workers", [1, 3])
def test_the_first_failure_in_order_is_raised_with_its_index(workers):
    later_failed = threading.Event()

    def native(batch):
        if batch == 1:
            assert workers == 1 or later_failed.wait(10)
            raise KeyError("one")
        if batch == 2:
            later_failed.set()
            raise ValueError("two")
        return batch

    with pytest.raises(BatchError, match="batch 1: KeyError") as caught:
        map_batches(native, negative, range(3), workers=workers)
    assert caught.value.index == 1 and isinstance(caught.value.__cause__, KeyError)


def test_a_failure_of_the_python_function_has_its_index_too():
    for native in (None, lambda batch: None):
        with pytest.raises(BatchError) as caught:
            map_batches(native, lambda batch: 1 // batch, [2, 1, 0], workers=2)
        assert caught.value.index == 2
        assert isinstance(caught.value.__cause__, ZeroDivisionError)


def test_after_a_failure_waiting_batches_are_dropped(monkeypatch):
    started, dropped = [], threading.Event()

    class Pool(optimized.ThreadPoolExecutor):
        def shutdown(self, wait=True, *, cancel_futures=False):
            super().shutdown(wait=False, cancel_futures=cancel_futures)
            dropped.set()  # only now the batches that are running may end
            super().shutdown(wait=wait)

    def native(batch):
        started.append(batch)
        if batch == 0:
            raise ValueError
        assert dropped.wait(10)
        return batch

    monkeypatch.setattr(optimized, "ThreadPoolExecutor", Pool)
    with pytest.raises(BatchError, match="batch 0"):
        map_batches(native, negative, range(1000), workers=2)
    # Two threads, and the one that ran batch 0 was free again. It may take one more batch, namely
    # the first that has not been dropped yet, whichever that is.
    assert started.count(0) == 1 and len(started) <= 3


def test_an_interruption_passes_through_as_it_is():
    def native(batch):
        raise KeyboardInterrupt

    for workers in (1, 2):
        with pytest.raises(KeyboardInterrupt):
            map_batches(native, negative, range(4), workers=workers)


def test_no_batches_and_wrong_arguments():
    assert map_batches(abs, negative, []) == map_batches(None, negative, []) == []
    for workers in (0, -1, 1.5, True):
        with pytest.raises(ValueError, match="workers"):
            map_batches(abs, negative, [1], workers=workers)


def test_the_extension_and_python_give_the_same():
    answers = [vector_answer(3, 40, seed=seed) for seed in range(6)]
    expected = baseline.map_batches(vectors_to_text, answers, workers=2)
    compiled = native_function("vectors_to_text")
    native = compiled and (lambda answer: compiled(answer, None, False, 6))
    assert map_batches(native, vectors_to_text, answers, workers=3) == expected
    with pytest.raises(BatchError, match="batch 4"):
        map_batches(native, vectors_to_text, [*answers[:4], b"{", *answers[4:]], workers=3)


def counted_during(call):
    """How far another Python thread counts, up to 1000, while ``call`` runs in this one.

    With a switch interval of many minutes, this thread keeps the interpreter lock until it gives it
    up by itself. So the other thread can only count if ``call`` releases the lock.
    """
    go, count = threading.Event(), 0

    def counter():
        nonlocal count
        go.wait(30)
        for _ in range(1000):
            count += 1

    thread = threading.Thread(target=counter, daemon=True)
    thread.start()
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1000)
    try:
        go.set()
        before = count
        call()
        after = count
    finally:
        sys.setswitchinterval(interval)
    thread.join(30)
    return before, after


with_lock = pytest.mark.skipif(
    not getattr(sys, "_is_gil_enabled", lambda: True)(), reason="this Python has no lock to release"
)


@with_lock
def test_the_counting_check_tells_the_two_kinds_of_calls_apart():
    noise = random.Random(1).randbytes(2_000_000)
    assert counted_during(lambda: zlib.compress(noise)) == (0, 1000)
    assert counted_during(lambda: sum(range(2_000_000))) == (0, 0)


@with_lock
def test_a_native_call_lets_other_python_threads_run():
    vectors, squares = native_function("vectors_to_text"), native_function("sum_of_squares")
    if vectors is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    long_answer = vector_answer(400, 1024)
    assert counted_during(lambda: vectors(long_answer, None, True, 6)) == (0, 1000)
    numbers = array("d", bytes(8 * 5_000_000))
    assert counted_during(lambda: squares(numbers)) == (0, 0)  # this one keeps it, and says so
