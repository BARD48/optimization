import itertools
import logging
import random
import threading
from collections import Counter

import pytest

from velopt.reliability.edge_log import EdgeReporter


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def reporter(**options):
    events, clock = [], Clock()
    return EdgeReporter(events.append, clock=clock, **options), events, clock


def test_only_the_edges_are_told_and_the_recovery_has_its_duration():
    log, events, clock = reporter(every=None, interval=None)
    assert log.recovered("db") is False
    assert log.degraded("db", "refused") is True
    for _ in range(499):
        clock.now += 0.5
        assert log.degraded("db", "timeout") is False
    clock.now += 0.5
    assert log.recovered("db") is True
    assert log.recovered("db") is False
    assert [(e.kind, e.count, e.new, e.seconds, e.detail) for e in events] == [
        ("degraded", 1, 1, 0.0, "refused"),
        ("recovered", 500, 499, 250.0, "timeout"),
    ]


def test_every_nth_report_gives_a_summary():
    log, events, _ = reporter(every=10, interval=None)
    told = [number for number in range(1, 36) if log.degraded("x")]
    assert told == [1, 11, 21, 31]
    assert [event.new for event in events] == [1, 10, 10, 10]


def test_the_interval_counts_from_the_last_event():
    log, events, clock = reporter(every=None, interval=60)
    log.degraded("x")
    for _ in range(200):
        clock.now += 1
        log.degraded("x")
    assert [event.seconds for event in events] == [0, 60, 120, 180]
    assert all(event.kind == "still degraded" for event in events[1:])


def test_a_new_phase_starts_from_zero():
    log, events, clock = reporter(every=3, interval=None)
    for _ in range(2):
        for _ in range(4):
            log.degraded("x")
        clock.now += 5
        log.recovered("x")
    first, second = events[: len(events) // 2], events[len(events) // 2 :]
    assert first == second and first[-1].seconds == 5 and first[-1].count == 4


@pytest.mark.parametrize("seed", range(10))
def test_every_report_is_counted_exactly_once(seed):
    pick = random.Random(seed)
    log, events, clock = reporter(
        every=pick.choice([None, 1, 7]), interval=pick.choice([None, 2.0, 30.0])
    )
    sent = Counter()
    for _ in range(3000):
        clock.now += pick.random()
        key = pick.choice("abc")
        if pick.random() < 0.9:
            sent[key] += 1
            log.degraded(key)
        else:
            log.recovered(key)
    log.flush()
    counted = Counter()
    for event in events:
        counted[event.key] += event.new
    assert counted == sent
    before = len(events)
    log.flush()
    assert len(events) == before


def test_counts_are_complete_with_many_threads():
    log, events, _ = reporter(every=50, interval=None)
    barrier, sent = threading.Barrier(8), Counter()

    def work(number):
        pick = random.Random(number)
        barrier.wait(10)
        mine = 0
        for _ in range(1500):
            if pick.random() < 0.97:
                log.degraded("shared")
                mine += 1
            else:
                log.recovered("shared")
        sent[number] = mine

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    log.flush()
    assert sum(event.new for event in events) == sum(sent.values())
    # Edges alternate: between two beginnings there is always one recovery.
    edges = [event.kind for event in events if event.kind != "still degraded"]
    assert all(a != b for a, b in itertools.pairwise(edges))


def test_an_emit_that_reports_itself_does_not_hang():
    seen = []

    def emit(event):
        seen.append(event.key)
        if event.key == "db":
            log.degraded("log store")

    log = EdgeReporter(emit)
    done = threading.Thread(target=log.degraded, args=("db",), daemon=True)
    done.start()
    done.join(5)
    assert not done.is_alive() and seen == ["db", "log store"]


def test_a_failing_emit_reaches_the_caller_and_leaves_the_state_right():
    def emit(event):
        raise OSError("disk full")

    log = EdgeReporter(emit)
    with pytest.raises(OSError, match="disk full"):
        log.degraded("db")
    assert log.degraded("db") is False  # the edge was used up


def test_the_default_goes_to_the_logger(caplog):
    log = EdgeReporter()
    with caplog.at_level(logging.INFO):
        log.degraded("db", "refused")
        log.degraded("db", "refused")
        log.recovered("db")
    assert [record.levelno for record in caplog.records] == [logging.WARNING, logging.INFO]
    assert caplog.records[0].getMessage() == "db: degraded: refused"
    assert "2 reports (1 new)" in caplog.records[1].getMessage()


@pytest.mark.parametrize("options", [{"every": 0}, {"interval": 0}, {"interval": -1}])
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError):
        EdgeReporter(**options)
