import math
import random

import pytest

from velopt.concurrency.smallest_first import AgingQueue
from velopt.concurrency.smallest_first.baseline import FifoQueue, SmallestFirstQueue


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def drain(queue):
    return [queue.pop() for _ in range(len(queue))]


def test_smallest_first_and_equal_sizes_in_order_of_arrival():
    pick = random.Random(1)
    queue, strict = AgingQueue(10, clock=Clock()), SmallestFirstQueue()
    sizes = [pick.randrange(8) for _ in range(500)]
    for number, size in enumerate(sizes):
        queue.push((size, number), size)
        strict.push((size, number), size)
    assert drain(queue) == drain(strict) == sorted((size, n) for n, size in enumerate(sizes))


def test_without_patience_it_is_first_in_first_out():
    queue, plain = AgingQueue(0, clock=Clock()), FifoQueue()
    for number in range(100):
        queue.push(number, 100 - number)
        plain.push(number, 100 - number)
    assert drain(queue) == drain(plain)


def test_an_item_older_than_its_patience_goes_first():
    clock = Clock()
    queue = AgingQueue(60, clock=clock)
    queue.push("big", 1000)
    clock.now = 59.9
    queue.push("small", 1)
    queue.push("small too", 1)
    assert queue.pop() == "small"
    clock.now = 60
    assert drain(queue) == ["big", "small too"]


def test_an_item_may_have_a_patience_of_its_own():
    clock = Clock()
    queue = AgingQueue(100, clock=clock)
    queue.push("patient", 9)
    queue.push("urgent", 10, patience=5)
    queue.push("never", 11, patience=math.inf)
    clock.now = 5
    queue.push("tiny", 1)
    assert queue.pop() == "urgent"
    clock.now = 1000
    assert drain(queue) == ["patient", "tiny", "never"]


def test_random_load_against_a_simple_model():
    pick, clock = random.Random(2), Clock()
    queue, waiting = AgingQueue(20, clock=clock), []
    for number in range(4000):
        clock.now += pick.choice([0, 0, 1, 3])
        if pick.random() < 0.52:
            size, patience = pick.randrange(50), pick.choice([None, 0, 5, 80])
            queue.push(number, size, patience)
            waiting.append((clock.now + (20 if patience is None else patience), number, size))
        elif waiting:
            late = min(waiting)
            expected = late if late[0] <= clock.now else min(waiting, key=lambda w: (w[2], w[1]))
            waiting.remove(expected)
            assert queue.pop() == expected[1]
        assert len(queue) == len(waiting)


def test_nothing_waits_for_ever_while_smaller_items_keep_coming():
    clock = Clock()
    patient, strict = AgingQueue(50, clock=clock), SmallestFirstQueue()
    waited = None
    for queue in (patient, strict):
        queue.push("big", 1000)
    for second in range(1000):
        clock.now += 1
        for queue in (patient, strict):
            queue.push("small", 1)
        if patient.pop() == "big":
            waited = second + 1
        assert strict.pop() == "small"
    assert waited == 50


def test_entries_of_items_long_gone_do_not_pile_up():
    clock = Clock()
    # A big item that never becomes late keeps its place while many small ones pass...
    queue = AgingQueue(math.inf, clock=clock)
    queue.push("big", 1000)
    for _ in range(5000):
        queue.push("small", 1)
        assert queue.pop() == "small"
        assert len(queue._by_due) + len(queue._by_size) < 50
    # ...and items that all leave because they are late, never by size.
    queue = AgingQueue(1, clock=clock)
    queue.push("smallest", 0, patience=math.inf)
    for _ in range(5000):
        queue.push("late", 5)
        clock.now += 1
        assert queue.pop() == "late"
        assert len(queue._by_due) + len(queue._by_size) < 50


def test_items_are_never_compared():
    queue = AgingQueue(1, clock=Clock())
    items = [object(), None, {"a": 1}, object()]
    for item in items:
        queue.push(item, 1)
    assert drain(queue) == items


def test_empty_queues_and_wrong_numbers():
    queue = AgingQueue(1)
    with pytest.raises(IndexError, match="empty"):
        queue.pop()
    for wrong in (-1, math.nan):
        with pytest.raises(ValueError, match="patience"):
            AgingQueue(wrong)
        with pytest.raises(ValueError, match="size"):
            queue.push("x", wrong)
        with pytest.raises(ValueError, match="patience"):
            queue.push("x", 1, patience=wrong)
    assert len(queue) == 0
    queue.push("x", 1)
    assert queue.pop() == "x"
