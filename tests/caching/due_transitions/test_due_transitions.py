import math
import random
import threading

import pytest

from velopt.caching.due_transitions import Transition, TransitionClock, baseline, benchmark


class Time:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


class Log:
    def __init__(self):
        self.calls = []

    def __call__(self, transitions, position):
        self.calls.append(([(one.item, one.at) for one in transitions], position))

    def dates(self):
        return [pair for pairs, _ in self.calls for pair in pairs]


def make(position=None, now=0.0):
    time, log = Time(now), Log()
    return TransitionClock(log, position=position, clock=time), time, log


def test_random_changes_against_looking_at_everything():
    pick = random.Random(1)
    for _ in range(30):
        time, fast_log, slow_log = Time(), Log(), Log()
        fast = TransitionClock(fast_log, clock=time)
        slow = baseline.ScanningClock(slow_log, clock=time)
        for _ in range(300):
            action, item = pick.random(), pick.randrange(12)
            if action < 0.4:
                dates = [time.now + pick.randrange(-5, 30) for _ in range(pick.randrange(4))]
                fast.schedule(item, dates)
                slow.schedule(item, dates)
            elif action < 0.5:
                fast.remove(item)
                slow.remove(item)
            else:
                time.now += pick.randrange(6)
                assert fast.tick() == slow.tick()
        assert [(sorted(p), at) for p, at in fast_log.calls] == [
            (sorted(p), at) for p, at in slow_log.calls
        ]
        assert fast.position == slow.position and len(fast_log.calls) > 10


def test_a_date_is_reported_once_and_not_before_it_is_reached():
    clock, time, log = make()
    clock.schedule("a", [10.0])
    for now, count in ((9.99, 0), (10.0, 1), (10.0, 0), (11.0, 0)):
        time.now = now
        assert clock.tick() == count
    assert log.calls == [([("a", 10.0)], 10.0)]


def test_several_dates_are_one_event_in_their_order():
    clock, time, log = make()
    clock.schedule("late", [30.0, 5.0])
    clock.schedule("early", [10.0, 10.0, 99.0])
    clock.schedule("same", [10.0])
    time.now = 50.0
    assert clock.tick() == 4
    assert log.calls == [([("late", 5.0), ("early", 10.0), ("same", 10.0), ("late", 30.0)], 50.0)]
    assert clock.next_due() == 99.0


def test_a_moved_or_removed_date_is_not_reported():
    clock, time, log = make()
    clock.schedule("moved", [10.0])
    clock.schedule("removed", [10.0])
    clock.schedule("moved", [20.0, None])
    clock.remove("removed")
    clock.remove("unknown")
    assert clock.next_due() == 20.0
    time.now = 15.0
    assert clock.tick() == 0
    time.now = 25.0
    assert clock.tick() == 1 and log.dates() == [("moved", 20.0)]
    assert clock.next_due() is None


def test_moved_away_and_back_is_still_reported_once():
    clock, time, log = make()
    for dates in ([10.0], [20.0], [10.0]):
        clock.schedule("a", dates)
        clock.schedule("b", dates)
    time.now = 30.0
    assert clock.tick() == 2 and sorted(log.dates()) == [("a", 10.0), ("b", 10.0)]


def test_a_restart_catches_up_and_repeats_nothing():
    dates = {"a": [10.0, 40.0], "b": [20.0], "c": [30.0]}
    clock, time, log = make()
    for item, own in dates.items():
        clock.schedule(item, own)
    time.now = 12.0
    clock.tick()
    stored = log.calls[-1][1]
    # The process is down until 35.
    clock, time, log = make(position=stored, now=35.0)
    for item, own in dates.items():
        clock.schedule(item, own)
    assert clock.tick() == 2 and log.dates() == [("b", 20.0), ("c", 30.0)]
    assert clock.next_due() == 40.0


def test_a_failure_is_passed_on_and_everything_is_reported_again():
    time, seen = Time(), []

    def on_due(transitions, position):
        seen.append(([one.at for one in transitions], position))
        if len(seen) == 1:
            raise OSError("database is down")

    clock = TransitionClock(on_due, clock=time)
    clock.schedule("a", [1.0, 2.0])
    time.now = 5.0
    with pytest.raises(OSError, match="database"):
        clock.tick()
    assert clock.position == 0.0 and clock.next_due() == 1.0
    time.now = 6.0
    assert clock.tick() == 2 and clock.tick() == 0
    assert seen == [([1.0, 2.0], 5.0), ([1.0, 2.0], 6.0)] and clock.position == 6.0


def test_a_date_in_the_past_belongs_to_the_write_that_sets_it():
    clock, time, _ = make(now=100.0)
    clock.schedule("a", [50.0, 100.0, 101.0])
    time.now = 200.0
    assert clock.tick() == 1


def test_a_clock_that_is_set_back_repeats_nothing():
    clock, time, log = make()
    clock.schedule("a", [10.0, 20.0])
    time.now = 15.0
    clock.tick()
    time.now = 5.0
    assert clock.tick() == 0 and clock.position == 15.0
    clock.schedule("a", [10.0, 20.0])  # written again while the time is wrong
    time.now = 21.0
    assert clock.tick() == 1 and log.dates() == [("a", 10.0), ("a", 20.0)]


def test_on_due_may_use_the_clock():
    time = Time()

    def on_due(transitions, position):
        for one in transitions:
            clock.schedule(one.item, [one.at + 10.0])  # repeats every ten seconds

    clock = TransitionClock(on_due, clock=time)
    clock.schedule("a", [10.0])
    for now in (10.0, 20.0, 30.0):
        time.now = now
        assert clock.tick() == 1 and clock.next_due() == now + 10.0


def test_the_queue_does_not_grow_with_changes():
    clock, time, log = make()
    for number in range(5_000):
        clock.schedule(number % 10, [1000.0 + number])
        assert len(clock._queue) <= 2 * 10 + 65
    time.now = 1e6
    assert clock.tick() == 10 and len(log.dates()) == 10
    assert clock._valid == 0 and clock._dates == {} and clock._queue == []


@pytest.mark.parametrize("bad", [math.nan, math.inf])
def test_dates_must_be_finite(bad):
    clock, _, _ = make()
    clock.schedule("a", [5.0])
    with pytest.raises(ValueError, match="finite"):
        clock.schedule("a", [1.0, bad])
    assert clock.next_due() == 5.0  # the old date is still there
    with pytest.raises(ValueError, match="position"):
        TransitionClock(print, position=bad)


def test_threads_that_schedule_while_another_ticks():
    time, log = Time(), Log()
    clock = TransitionClock(log, clock=time)
    start = threading.Barrier(5)

    def write(number):
        start.wait(5)
        for step in range(300):
            clock.schedule((number, step), [float(step % 50 + 1)])

    threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
    for thread in threads:
        thread.start()
    start.wait(5)
    for _ in range(100):
        clock.tick()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    time.now = 50.0
    clock.tick()
    assert len(log.dates()) == len(set(log.dates())) == 1200


def test_the_benchmark_agrees_and_transitions_are_values():
    plan = benchmark.make(100, 50)
    slow, fast = (variant.run(plan) for variant in benchmark.SUITE.variants)
    assert slow == fast and any(slow.events)
    assert Transition("a", 1.0) == Transition("a", 1.0)
