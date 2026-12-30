import threading
import weakref

import pytest

from velopt.caching.release_before_rebuild import ExclusiveSnapshot
from velopt.caching.release_before_rebuild.baseline import SwappedSnapshot


class Big:
    def __init__(self, key, version):
        self.key = key
        self.version = version


class Builder:
    """Remembers what it built, by weak reference, and what was alive when a build began."""

    def __init__(self):
        self.now = 0.0
        self.built = []
        self.alive_at_start = []
        self.hook = lambda key: None

    def clock(self):
        return self.now

    def __call__(self, key):
        self.alive_at_start.append(sum(ref() is not None for ref in self.built))
        self.hook(key)
        value = Big(key, len(self.built) + 1)
        self.built.append(weakref.ref(value))
        return value


@pytest.fixture
def builder():
    return Builder()


@pytest.fixture
def snapshot(builder):
    return ExclusiveSnapshot(builder, max_age=10, clock=builder.clock)


def in_threads(*works):
    results = [None] * len(works)

    def call(number, work):
        try:
            results[number] = work()
        except BaseException as error:
            results[number] = error

    threads = [threading.Thread(target=call, args=item, daemon=True) for item in enumerate(works)]
    for thread in threads:
        thread.start()
    return threads, results


def join(threads):
    for thread in threads:
        thread.join(5)
    assert not any(thread.is_alive() for thread in threads)


def test_the_old_object_is_gone_when_the_build_starts(builder, snapshot):
    for expected in range(1, 5):
        assert snapshot.get("k").version == expected
        builder.now += 10
    assert builder.alive_at_start == [0, 0, 0, 0]


def test_the_usual_way_holds_two(builder):
    swapped = SwappedSnapshot(builder, max_age=10, clock=builder.clock)
    for _ in range(3):
        swapped.get("k")
        builder.now += 10
    assert builder.alive_at_start == [0, 1, 1]


def test_waiting_threads_do_not_keep_the_old_object(builder, snapshot):
    snapshot.get("k")
    builder.now = 10
    all_have_read_it, first_look = threading.Barrier(6), threading.local()

    def clock():
        # A thread's first call comes right after it has read the expired object.
        if not hasattr(first_look, "done"):
            first_look.done = True
            all_have_read_it.wait(5)
        return builder.now

    snapshot._clock = clock
    waiting = threading.Event()
    seen = []

    def hold(key):
        for _ in range(200):  # until the other five have let go of it and wait for the lock
            seen.append(builder.built[0]() is None)
            if seen[-1]:
                break
            waiting.wait(0.01)

    builder.hook = hold
    threads, results = in_threads(*[lambda: snapshot.get("k")] * 6)
    join(threads)
    assert seen[-1]
    assert {result.version for result in results} == {2}


def test_an_object_lives_until_its_age_counted_from_the_start_of_the_build(builder, snapshot):
    builder.hook = lambda key: setattr(builder, "now", builder.now + 4)
    first = snapshot.get("k")
    builder.now = 9.99
    assert snapshot.get("k") is first
    builder.now = 10
    assert snapshot.get("k").version == 2


def test_a_reader_keeps_its_complete_object(builder, snapshot):
    old = snapshot.get("k")
    builder.now = 10
    new = snapshot.get("k")
    assert (old.version, new.version) == (1, 2)
    assert builder.alive_at_start == [0, 1]  # the reader holds it, not the cache
    del old
    assert builder.built[0]() is None


def test_a_failed_build_leaves_nothing(builder, snapshot):
    snapshot.get("k")
    builder.now = 10

    def fail(key):
        raise OSError("source is gone")

    builder.hook = fail
    for _ in range(2):
        with pytest.raises(OSError, match="gone"):
            snapshot.get("k")
    assert builder.built[0]() is None  # the expired one is not kept as a fallback
    builder.hook = lambda key: None
    assert snapshot.get("k").version == 2


def test_one_thread_builds_for_all(builder, snapshot):
    start = threading.Barrier(8)

    def ask():
        start.wait(5)
        return snapshot.get("k")

    threads, results = in_threads(*[ask] * 8)
    join(threads)
    assert len(builder.built) == 1 and all(result is results[0] for result in results)


def test_one_key_does_not_block_another(builder, snapshot):
    building, go_on = threading.Event(), threading.Event()

    def hold(key):
        if key == "slow":
            building.set()
            assert go_on.wait(5)

    builder.hook = hold
    threads, results = in_threads(lambda: snapshot.get("slow"))
    assert building.wait(5)
    others, others_results = in_threads(lambda: snapshot.get("quick"))
    join(others)
    assert others_results[0].key == "quick" and results == [None]
    go_on.set()
    join(threads)
    assert results[0].key == "slow"


def test_drop_during_a_build_removes_what_was_being_built(builder, snapshot):
    building, go_on = threading.Event(), threading.Event()

    def hold(key):
        building.set()
        assert go_on.wait(5)

    builder.hook = hold
    reader, results = in_threads(lambda: snapshot.get("k"))
    assert building.wait(5)
    dropper, _ = in_threads(lambda: snapshot.drop("k"))
    go_on.set()
    join(reader + dropper)
    assert results[0].version == 1
    # Whichever came first, a build that began before the drop is not served after it.
    assert snapshot.get("k").version == 2


def test_drop_and_drop_expired(builder, snapshot):
    snapshot.drop("unknown")
    snapshot.get("a")
    builder.now = 5
    snapshot.get("b")
    assert snapshot.drop_expired() == 0
    builder.now = 10
    assert snapshot.drop_expired() == 1
    assert [ref() is None for ref in builder.built] == [True, False]
    snapshot.drop("b")
    assert builder.built[1]() is None
    assert snapshot.drop_expired() == 0


def test_none_is_an_object_like_any_other():
    calls = []
    snapshot = ExclusiveSnapshot(calls.append, max_age=10)
    assert snapshot.get("k") is None and snapshot.get("k") is None
    assert calls == ["k"]


@pytest.mark.parametrize("age", [0, -1, float("nan")])
def test_a_wrong_age_is_refused(age, builder):
    with pytest.raises(ValueError, match="max_age"):
        ExclusiveSnapshot(builder, max_age=age)
