import gc
import random
import threading
import weakref

import pytest

from velopt.measurement.live_objects import LiveGauge
from velopt.measurement.live_objects.baseline import HandGauge


class Item:
    """Equal to every other one and without a hash: only its identity can tell it apart."""

    def __eq__(self, other):
        return isinstance(other, Item)

    __hash__ = None


@pytest.fixture
def no_collector():
    gc.collect()
    gc.disable()
    yield
    gc.enable()


@pytest.mark.parametrize("seed", range(10))
def test_random_histories_agree_with_a_list(seed, no_collector):
    rng = random.Random(seed)
    gauge, by_hand, held = LiveGauge(), HandGauge(), []
    for _ in range(500):
        if rng.random() < 0.55:
            held.append(gauge.track(Item()))
            by_hand.opened()
        elif held:
            del held[rng.randrange(len(held))]
            by_hand.closed()
        assert gauge.count == by_hand.count == len(held)
    alive = gauge.alive()
    assert len(alive) == len(held)
    assert all(found is item for found, item in zip(alive, held, strict=True))


def test_an_object_ends_as_early_as_without_the_gauge(no_collector):
    gauge = LiveGauge()
    item = Item()
    assert gauge.track(item) is item
    watch = weakref.ref(item)
    assert gauge.alive() == [item] and gauge.count == 1
    del item
    assert watch() is None and gauge.count == 0 and gauge.alive() == []


def test_an_object_dropped_by_an_exception_is_not_counted_for_ever():
    gauge = LiveGauge()

    def fail():
        gauge.track(Item())
        raise OSError

    for _ in range(3):
        with pytest.raises(OSError):
            fail()
    gc.collect()
    assert gauge.count == 0


def test_a_cycle_counts_until_the_collector_has_run(no_collector):
    gauge = LiveGauge()
    item = gauge.track(Item())
    item.me = item
    del item
    assert gauge.count == 1
    gc.collect()
    assert gauge.count == 0


def test_tracking_twice_counts_once():
    gauge = LiveGauge()
    item = gauge.track(gauge.track(Item()))
    assert gauge.count == 1
    del item
    assert gauge.count == 0


def test_addresses_that_are_used_again_do_not_mix_up_the_count(no_collector):
    gauge, seen = LiveGauge(), set()
    kept = gauge.track(Item())
    for _ in range(1000):
        item = gauge.track(Item())
        seen.add(id(item))
        assert gauge.count == 2
        del item
        assert gauge.count == 1
    assert gauge.alive()[0] is kept
    assert len(seen) < 1000  # Addresses did repeat.


def test_the_gauge_may_go_first_and_leaves_nothing_behind(no_collector):
    gauge = LiveGauge()
    item = gauge.track(Item())
    watch = weakref.ref(gauge)
    del gauge
    assert watch() is None
    assert weakref.getweakrefcount(item) == 0


def test_two_gauges_do_not_disturb_each_other():
    one, two = LiveGauge(), LiveGauge()
    item = one.track(two.track(Item()))
    other = one.track(Item())
    assert (one.count, two.count) == (2, 1)
    del item
    assert (one.count, two.count) == (1, 0)
    del other


def test_many_threads_leave_an_exact_count():
    gauge, start, mistakes = LiveGauge(), threading.Barrier(9), []
    shared = [Item() for _ in range(200)]
    kept = [[] for _ in range(8)]

    def work(number):
        rng = random.Random(number)
        start.wait(10)
        for step in range(1500):
            item = gauge.track(Item())
            if rng.random() < 0.3:
                item.me = item  # Only the collector can end this one, in whichever thread it runs.
            if rng.random() < 0.1:
                kept[number].append(item)
            gauge.track(shared[step % len(shared)])

    def read():
        start.wait(10)
        for _ in range(100):
            if any(item is None for item in gauge.alive()) or gauge.count < 0:
                mistakes.append("a wrong reading")

    threads = [threading.Thread(target=work, args=(number,), daemon=True) for number in range(8)]
    threads.append(threading.Thread(target=read, daemon=True))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads) and not mistakes
    gc.collect()
    assert gauge.count == len(shared) + sum(map(len, kept))
    kept.clear()
    gc.collect()
    assert gauge.count == len(shared)


def test_the_collector_may_run_at_any_moment():
    gauge = LiveGauge()
    before = gc.get_threshold()
    gc.set_threshold(1)
    try:
        for _ in range(500):
            item = gauge.track(Item())
            item.me = item
            del item
            gauge.alive()
    finally:
        gc.set_threshold(*before)
    gc.collect()
    assert gauge.count == 0


class Slotted:
    __slots__ = ("value",)


@pytest.mark.parametrize("item", [1, "text", (1, 2), [], {}, None, Slotted()])
def test_objects_without_weak_references_are_refused(item):
    gauge = LiveGauge()
    with pytest.raises(TypeError, match=f"{type(item).__name__} objects cannot.*__weakref__"):
        gauge.track(item)
    assert gauge.count == 0


def test_counting_by_hand_drifts():
    gauge = HandGauge()
    gauge.opened()
    gauge.opened()
    gauge.closed()
    assert gauge.count == 1
