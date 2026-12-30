import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from experiments.concurrency.thread_offload_python import baseline, map_in_threads, optimized
from experiments.concurrency.thread_offload_python.benchmark import collatz_steps


@pytest.mark.parametrize("workers", [1, 2, 4, 9])
@pytest.mark.parametrize("count", [0, 1, 2, 7, 16, 17, 100, 503])
def test_the_results_are_those_of_the_loop(count, workers):
    pick = random.Random(count)
    items = [pick.randrange(1, 5000) for _ in range(count)]
    expected = baseline.map_in_a_loop(collatz_steps, items)
    assert map_in_threads(collatz_steps, items, workers=workers) == expected
    assert map_in_threads(collatz_steps, iter(items), workers=workers) == expected


def test_several_threads_take_part():
    together = threading.Barrier(3)

    def meet(_):
        return together.wait(10)  # breaks unless three threads are here at the same time

    assert sorted(map_in_threads(meet, range(3), workers=3)) == [0, 1, 2]


def test_the_first_error_in_order_is_raised_and_the_rest_is_dropped():
    asked, begun = [], threading.Event()

    def work(item):
        asked.append(item)
        if item == 0:
            begun.wait(10)
            raise LookupError(item)
        begun.set()
        return item

    before = threading.active_count()
    with pytest.raises(LookupError, match="0"):
        map_in_threads(work, range(1000), workers=2)
    assert threading.active_count() == before

    def fail(item):
        raise LookupError(item)

    with pytest.raises(LookupError, match="0"):
        map_in_threads(fail, range(50), workers=4)


def test_runs_that_have_not_begun_are_dropped_after_an_error(monkeypatch):
    asked, dropped = [], threading.Event()

    class Executor(ThreadPoolExecutor):
        def shutdown(self, wait=True, *, cancel_futures=False):
            super().shutdown(wait=False, cancel_futures=cancel_futures)
            if cancel_futures:
                dropped.set()
            super().shutdown(wait=wait)

    def work(item):
        asked.append(item)
        if item == 0:
            raise LookupError(item)
        dropped.wait(10)
        return item

    monkeypatch.setattr(optimized, "ThreadPoolExecutor", Executor)
    with pytest.raises(LookupError):
        map_in_threads(work, range(40), workers=1)  # four runs of ten items
    # The second run may have begun before the error was seen; the third and fourth did not.
    assert asked in ([0], [0, *range(10, 20)])


def test_wrong_workers():
    with pytest.raises(ValueError, match="workers"):
        map_in_threads(len, [], workers=0)
