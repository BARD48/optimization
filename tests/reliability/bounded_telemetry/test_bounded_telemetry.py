import threading
import time

import pytest

from velopt.reliability.bounded_telemetry import TelemetryBuffer
from velopt.reliability.bounded_telemetry.benchmark import SUITE


class Collector:
    """Remembers its batches; while ``open`` is not set it hangs."""

    def __init__(self, *, hangs=False):
        self.batches = []
        self.entered = threading.Event()
        self.open = threading.Event()
        if not hangs:
            self.open.set()

    def __call__(self, items):
        self.entered.set()
        assert self.open.wait(10)
        self.batches.append(items)

    @property
    def items(self):
        return [item for batch in self.batches for item in batch]


def ended(buffer):
    buffer._thread.join(5)
    return not buffer._thread.is_alive()


def test_everything_arrives_in_order_and_in_batches():
    collector = Collector()
    buffer = TelemetryBuffer(collector, capacity=1000, batch=7, interval=60)
    assert all(buffer.add(number) for number in range(100))
    assert buffer.close(5) and ended(buffer)
    assert collector.items == list(range(100))
    assert all(1 <= len(batch) <= 7 for batch in collector.batches)
    assert (buffer.sent, buffer.failed, buffer.dropped, buffer.waiting) == (100, 0, 0, 0)


def test_a_hanging_collector_blocks_neither_adding_nor_closing():
    collector = Collector(hangs=True)
    buffer = TelemetryBuffer(collector, capacity=50, batch=10, interval=60)
    for number in range(10):
        buffer.add(number)
    assert collector.entered.wait(5)  # ten items are in the collector's hands now
    kept = [buffer.add(number) for number in range(10, 500)]
    assert kept == [True] * 50 + [False] * 440
    assert (buffer.waiting, buffer.dropped) == (50, 440)
    assert not buffer.flush(0.01)
    start = time.monotonic()
    assert not buffer.close(0.05)
    assert time.monotonic() - start < 3  # not the ten seconds of the collector
    assert (buffer.waiting, buffer.dropped) == (0, 490)
    collector.open.set()
    assert ended(buffer)
    assert collector.items == list(range(10))  # nothing is sent after the deadline
    assert (buffer.sent, buffer.dropped) == (10, 490)
    assert not buffer.close(0)


def test_a_failing_collector_loses_only_its_batch():
    seen = []

    def send(items):
        seen.append(items)
        if len(seen) == 2:
            raise ConnectionError("down")

    buffer = TelemetryBuffer(send, batch=2, capacity=100, interval=60)
    for number in range(6):
        buffer.add(number)
    assert buffer.close(5)
    assert seen == [[0, 1], [2, 3], [4, 5]]
    assert (buffer.sent, buffer.failed) == (4, 2)
    assert isinstance(buffer.last_error, ConnectionError)


def test_a_few_items_do_not_wait_for_a_full_batch():
    collector = Collector()
    with TelemetryBuffer(collector, interval=0.01) as buffer:
        buffer.add("only one")
        assert collector.entered.wait(5)
    assert collector.items == ["only one"]


def test_flush_covers_what_was_added_before_it():
    collector = Collector()
    with TelemetryBuffer(collector, batch=100, capacity=1000, interval=60) as buffer:
        assert buffer.flush(1)  # nothing to do
        for number in range(250):
            buffer.add(number)
        assert buffer.flush(5)
        assert collector.items == list(range(250)) and buffer.sent == 250


def test_many_threads_lose_nothing_uncounted_and_keep_their_own_order():
    collector = Collector()
    buffer = TelemetryBuffer(collector, capacity=300, batch=16, interval=60)
    kept = {}

    def add(name):
        kept[name] = [number for number in range(1000) if buffer.add((name, number))]

    threads = [threading.Thread(target=add, args=(name,), daemon=True) for name in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert buffer.close(5)
    for name in range(6):
        assert [number for who, number in collector.items if who == name] == kept[name]
    assert buffer.sent == len(collector.items) == sum(map(len, kept.values()))
    assert buffer.sent + buffer.dropped == 6000


def test_adding_is_possible_while_the_same_thread_is_inside_an_add():
    """As when a signal handler records something and interrupts exactly here."""
    collector = Collector()
    buffer = TelemetryBuffer(collector)
    with buffer._work:
        assert buffer.add(1)
    assert buffer.close(5) and collector.items == [1]


def test_after_closing_items_are_dropped_and_counted():
    collector = Collector()
    with TelemetryBuffer(collector) as buffer:
        buffer.add(1)
    assert ended(buffer)
    assert not buffer.add(2) and buffer.dropped == 1
    assert buffer.close(1) and buffer.flush(1)
    assert collector.items == [1]


def test_a_buffer_without_items_closes_at_once():
    collector = Collector()
    buffer = TelemetryBuffer(collector, interval=60)
    assert buffer.close(5) and ended(buffer)
    assert collector.batches == []


@pytest.mark.parametrize(
    "options", [{"batch": 0}, {"capacity": 10, "batch": 11}, {"interval": 0}, {"interval": -1}]
)
def test_wrong_arguments(options):
    before = threading.active_count()
    with pytest.raises(ValueError):
        TelemetryBuffer(print, **options)
    assert threading.active_count() == before


def test_the_benchmark_delivers_the_same_items():
    load = SUITE.datasets["small"]()
    usual, bounded = (variant.run(load) for variant in SUITE.variants)
    assert usual.delivered == load.items and SUITE.equivalent(usual, bounded)
