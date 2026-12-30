import math
import random
import threading
import time

import pytest

from velopt.measurement.ring_samples import FoldedSample, RingSampler, baseline


def threads():
    return [thread for thread in threading.enumerate() if thread.name == "ring-sampler"]


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not threads()


def until(condition, limit=10.0):
    end = time.monotonic() + limit
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.001)


def folded(samples, size):
    """The slow truth: cut the whole list into groups."""
    groups = [samples[start : start + size] for start in range(0, len(samples), size)]
    return [
        FoldedSample(
            group[0][0],
            min(value for _, value in group),
            max(value for _, value in group),
            sum(value for _, value in group),
            len(group),
        )
        for group in groups
    ]


@pytest.mark.parametrize("count", [0, 1, 3, 4, 5, 12, 47, 48, 49, 64, 500])
@pytest.mark.parametrize(("capacity", "fold", "levels"), [(5, 4, 3), (1, 2, 4), (100, 3, 1)])
def test_every_level_agrees_with_folding_a_list(count, capacity, fold, levels):
    pick, sampler = (
        random.Random(count),
        RingSampler(float, capacity=capacity, fold=fold, levels=levels),
    )
    samples = [(number, pick.randint(-1000, 1000)) for number in range(count)]
    for sample in samples:
        sampler.add(*sample)
    assert sampler.recent() == samples[-capacity:]
    for level in range(levels):
        size = fold**level
        full, rest = divmod(count, size)
        truth = folded(samples, size)
        keep = truth[max(0, full - capacity) : full] + (truth[full:] if rest else [])
        assert sampler.history(level) == keep


def test_the_lowest_highest_and_mean_value_survive_folding():
    pick, sampler = random.Random(1), RingSampler(float, capacity=50, fold=10, levels=3)
    values = [pick.gauss(0, 100) for _ in range(4321)]
    for at, value in enumerate(values):
        sampler.add(at, value)
    rows = sampler.history(2)
    assert min(row.low for row in rows) == min(values)
    assert max(row.high for row in rows) == max(values)
    count = sum(row.count for row in rows)
    assert count == 4321
    assert sum(row.mean * row.count for row in rows) / count == pytest.approx(
        math.fsum(values) / 4321
    )


def test_the_memory_is_fixed():
    sampler = RingSampler(float, capacity=10, fold=2, levels=3)

    def sizes():
        rings = sampler._rings
        return [
            len(column) for ring in rings for column in (ring.at, ring.low, ring.total, ring.count)
        ]

    before = sizes()
    for at in range(5000):
        sampler.add(at, at)
    assert sizes() == before == [10] * 12
    assert sum(len(sampler.history(level)) for level in range(3)) <= 3 * 10 + 2


def test_a_reading_that_fails_is_counted_and_not_made_up():
    answers = iter([1.0, None, OSError("gone"), math.nan, 2.0])

    def read():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    clock = iter([10.0, 20.0])
    sampler = RingSampler(read, clock=lambda: next(clock))
    for _ in range(5):
        sampler.sample()
    assert sampler.recent() == [(10.0, 1.0), (20.0, 2.0)] and sampler.missed == 3


def test_the_thread_samples_and_ends():
    calls = []

    def read():
        calls.append(threading.current_thread().name)
        return len(calls)

    with RingSampler(read, interval=0.001) as sampler:
        until(lambda: len(sampler.recent()) >= 5)
        assert len(threads()) == 1
    taken = len(calls)
    time.sleep(0.02)
    assert len(calls) == taken and set(calls) == {"ring-sampler"}
    values = [value for _, value in sampler.recent()]
    assert values == list(range(1, taken + 1))


def test_stopping_does_not_wait_for_the_interval():
    sampler = RingSampler(lambda: 1.0, interval=3600)
    sampler.start()
    until(sampler.recent)
    start = time.monotonic()
    sampler.stop()
    assert time.monotonic() - start < 5
    sampler.stop()  # may be repeated


def test_it_starts_once_and_again_after_a_stop():
    sampler = RingSampler(lambda: 1.0, interval=3600)
    sampler.start()
    with pytest.raises(RuntimeError, match="already"):
        sampler.start()
    until(lambda: len(sampler.recent()) == 1)
    sampler.stop()
    sampler.start()
    until(lambda: len(sampler.recent()) == 2)
    sampler.stop()


def test_an_error_in_the_block_ends_the_thread():
    with pytest.raises(KeyError), RingSampler(lambda: 1.0, interval=3600):
        raise KeyError("x")
    assert not threads()


def test_reading_while_samples_arrive_sees_whole_rows():
    with RingSampler(lambda: 5.0, interval=1e-6, capacity=20, fold=2, levels=3) as sampler:
        until(lambda: sampler._rings[2].written > 10)
        for _ in range(50):
            for level in range(3):
                rows = sampler.history(level)
                assert all(row.low == row.high == row.mean == 5.0 for row in rows)
                assert all(row.count == 2**level for row in rows[:-1])


@pytest.mark.parametrize("options", [{"interval": 0}, {"capacity": 0}, {"fold": 1}, {"levels": 0}])
def test_impossible_sizes_are_refused(options):
    with pytest.raises(ValueError):
        RingSampler(float, **options)


def test_the_list_keeps_everything():
    sampler = baseline.ListSampler(lambda: 1.0, clock=lambda: 2.0)
    for _ in range(100):
        sampler.sample()
    assert sampler.samples == [(2.0, 1.0)] * 100
