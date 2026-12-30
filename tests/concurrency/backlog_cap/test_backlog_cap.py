import threading

import pytest

from velopt.concurrency.backlog_cap import BacklogCap, baseline


class Clock:
    now = 50.0

    def __call__(self):
        return self.now


@pytest.fixture
def queues(tmp_path):
    made = []

    def make(**options):
        options = {"per_class": {"a": 2, "b": 5}, "total": 4, **options}
        made.append(BacklogCap(tmp_path / "q.db", **options))
        return made[-1]

    yield make
    for queue in made:
        queue.close()


def test_the_class_limit_and_the_total_limit(queues):
    queue = queues()
    assert [queue.offer("a", str(n)).accepted for n in range(3)] == [True, True, False]
    refused = queue.offer("a", "x")
    assert (refused.ahead, refused.refused_by, refused.id) == (2, "class", None)
    assert [queue.offer("b", str(n)).accepted for n in range(3)] == [True, True, False]
    last = queue.offer("b", "y")
    assert (last.ahead, last.refused_by) == (4, "total")
    assert queue.waiting() == 4 and queue.waiting("a") == 2


def test_taken_and_cancelled_items_leave_the_count(queues):
    queue = queues()
    first = queue.offer("a", "1")
    second = queue.offer("a", "2")
    assert (first.ahead, second.ahead) == (0, 1)
    assert queue.cancel(second.id) and not queue.cancel(second.id)
    assert queue.offer("a", "3").accepted
    assert queue.take("a").payload == "1"
    assert queue.take().payload == "3"
    assert queue.take() is None and queue.take("b") is None


def test_expired_items_free_their_place(queues):
    clock = Clock()
    queue = queues(clock=clock)
    queue.offer("a", "old", ttl=10)
    queue.offer("a", "kept")
    clock.now += 9.9
    assert not queue.offer("a", "early").accepted
    clock.now += 0.1
    assert queue.offer("a", "new").accepted
    assert [queue.take().payload for _ in range(2)] == ["kept", "new"]


def test_order_matches_the_open_queue_below_the_limits(queues):
    queue, usual = queues(total=100, per_class={"a": 50, "b": 50}), baseline.OpenQueue()
    for number in range(30):
        work = "ab"[number % 2]
        assert queue.offer(work, str(number)).ahead == usual.offer(work, str(number)).ahead
    for _ in range(31):
        ours, theirs = queue.take(), usual.take()
        assert (ours and ours.payload) == (theirs and theirs.payload)


def test_several_threads_and_connections_cannot_overfill(queues):
    shared = [queues(per_class={"a": 25}, total=100), queues(per_class={"a": 25}, total=100)]
    accepted = []

    def produce(queue):
        accepted.extend(queue.offer("a", "x").accepted for _ in range(20))

    threads = [threading.Thread(target=produce, args=(shared[n % 2],)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert sum(accepted) == 25 == shared[0].waiting()


def test_a_failed_call_changes_nothing_and_the_queue_stays_usable(queues):
    queue = queues()
    with pytest.raises(Exception, match="NOT NULL"):
        queue.offer("a", None)
    assert queue.waiting() == 0 and queue.offer("a", "ok").accepted


def test_wrong_arguments(queues, tmp_path):
    queue = queues()
    with pytest.raises(ValueError):
        queue.offer("zz", "x")
    with pytest.raises(ValueError):
        queue.offer("a", "x", ttl=0)
    for options in (
        {"per_class": {}, "total": 1},
        {"per_class": {"a": -1}, "total": 1},
        {"per_class": {"a": 1}, "total": -1},
    ):
        with pytest.raises(ValueError):
            BacklogCap(tmp_path / "bad.db", **options)
    closed = queues(total=0)
    assert closed.offer("b", "x").refused_by in {"class", "total"}
