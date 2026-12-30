import asyncio
import random
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from queue import Empty, Full

import pytest

from velopt.concurrency.drop_abandoned import AbandonableQueue, Counts
from velopt.concurrency.drop_abandoned.baseline import PlainQueue

LIMIT = 5


def drain(queue):
    items = []
    while len(queue):
        items.append(queue.get(timeout=0))
    return items


def test_without_leavers_it_is_the_plain_queue():
    queue, plain = AbandonableQueue(100), PlainQueue(100)
    for number in range(100):
        queue.put(number)
        plain.put(number)
    assert drain(queue) == drain(plain) == list(range(100))
    assert queue.counts == Counts(taken=100)


def test_abandoned_entries_are_never_handed_out_and_the_order_stays():
    pick, queue = random.Random(1), AbandonableQueue(1000)
    tickets = {number: queue.put(number) for number in range(1000)}
    left = set(pick.sample(range(1000), 400))
    assert all(queue.abandon(tickets[number]) for number in left)
    assert drain(queue) == [number for number in range(1000) if number not in left]
    assert queue.counts == Counts(taken=600, abandoned=400)


def test_an_abandoned_entry_gives_its_place_back_at_once():
    queue = AbandonableQueue(2)
    queue.put("first")
    second = queue.put("second")
    with pytest.raises(Full, match="2 entries"):
        queue.put("third")
    assert queue.abandon(second)
    for _ in range(1000):
        assert queue.abandon(queue.put("gone"))
    queue.put("third")
    assert drain(queue) == ["first", "third"]


def test_work_marked_as_kept_runs_although_its_caller_left():
    queue = AbandonableQueue(10)
    write, read = queue.put("write", keep=True), queue.put("read")
    assert [queue.abandon(write), queue.abandon(write), queue.abandon(read)] == [False, False, True]
    assert len(queue) == 1
    assert drain(queue) == ["write"]
    assert queue.counts == Counts(taken=1, abandoned=1, kept=1)


def test_abandoning_too_late_twice_or_with_a_wrong_ticket_changes_nothing():
    queue = AbandonableQueue(10)
    taken, gone = queue.put("taken"), queue.put("gone")
    assert queue.get() == "taken"
    assert not queue.abandon(taken)
    assert queue.abandon(gone)
    assert not queue.abandon(gone)
    assert not queue.abandon(999)
    assert queue.counts == Counts(taken=1, abandoned=1)


def test_every_entry_is_either_taken_or_abandoned_under_load():
    queue, taken, left = AbandonableQueue(50), [], []
    lock, pause = threading.Lock(), threading.Event()

    def worker():
        while (item := queue.get(timeout=LIMIT)) is not None:
            with lock:
                taken.append(item)

    def put(item, **options):
        for _ in range(10_000):  # the workers make room; a hard limit in case they do not
            try:
                return queue.put(item, **options)
            except Full:
                pause.wait(0.0005)
        raise AssertionError("no room")

    def caller(start):
        pick = random.Random(start)
        for number in range(start, start + 500):
            ticket = put(number)
            if pick.random() < 0.5 and queue.abandon(ticket):
                with lock:
                    left.append(number)

    with ThreadPoolExecutor(7) as pool:
        workers = [pool.submit(worker) for _ in range(3)]
        callers = [pool.submit(caller, start) for start in (0, 500, 1000, 1500)]
        for future in callers:
            future.result(LIMIT)
        for _ in workers:
            put(None, keep=True)
        for future in workers:
            future.result(LIMIT)
    assert sorted(taken + left) == list(range(2000))
    assert queue.counts == Counts(taken=len(taken) + 3, abandoned=len(left))


def test_a_waiting_worker_is_woken_by_new_work_only():
    queue = AbandonableQueue(5)
    with ThreadPoolExecutor(1) as pool:
        result = pool.submit(queue.get, LIMIT)
        queue.abandon(queue.put("maybe"))  # may be too late, may wake the worker for nothing
        queue.put("work")
        assert result.result(LIMIT) in ("maybe", "work")


def test_getting_from_an_empty_queue_ends_in_time():
    queue = AbandonableQueue(1)
    for timeout in (0, 0.01):
        with pytest.raises(Empty):
            queue.get(timeout=timeout)


def test_a_cancelled_task_takes_its_work_along():
    queue, ran = AbandonableQueue(10), []

    async def ask(name, keep=False):
        answer = Future()
        ticket = queue.put((name, answer), keep=keep)
        try:
            return await asyncio.wrap_future(answer)
        except asyncio.CancelledError:
            queue.abandon(ticket)
            raise

    async def main():
        tasks = [asyncio.create_task(ask(name, name == "write")) for name in ("a", "b", "write")]
        await asyncio.sleep(0)
        tasks[1].cancel()
        tasks[2].cancel()
        await asyncio.sleep(0)
        while len(queue):
            name, answer = queue.get(timeout=0)
            ran.append(name)
            if answer.set_running_or_notify_cancel():
                answer.set_result(name.upper())
        assert await tasks[0] == "A"

    asyncio.run(asyncio.wait_for(main(), LIMIT))
    assert ran == ["a", "write"]


def test_a_queue_without_places_is_refused():
    with pytest.raises(ValueError, match="at least 1"):
        AbandonableQueue(0)
