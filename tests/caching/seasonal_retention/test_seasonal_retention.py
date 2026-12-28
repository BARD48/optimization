import random
import threading

import pytest

from velopt.caching.seasonal_retention import SeasonalCounts, baseline, benchmark


class Time:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


def daily(**options):
    time = Time()
    return SeasonalCounts(24, lambda now: int(now) % 24, clock=time, **options), time


def by_definition(counts, now):
    """Each use weighs by how soon its part comes; the lowest sum of all parts is taken off."""
    size = len(counts)
    sums = [
        sum(counts[(start + ahead) % size] * (size - ahead) for ahead in range(size))
        for start in range(size)
    ]
    return (sums[now] - min(sums)) / (size * (sum(counts) + 2))


def test_the_priority_is_what_its_definition_says():
    pick = random.Random(1)
    for size in (2, 3, 7, 24):
        time = Time()
        habits = SeasonalCounts(size, lambda now, size=size: now % size, clock=time)
        true = [0] * size
        for _ in range(60):
            time.now = pick.choice([0, 1, pick.randrange(1000)])
            habits.used("item")
            true[time.now % size] += 1
            time.now = pick.randrange(1000)
            value = habits.priority("item")
            assert value == by_definition(true, time.now % size) and 0 <= value < 1


def test_the_priority_rises_before_the_usual_time_and_falls_after_it():
    counts, time = daily()
    time.now = 8
    for _ in range(10):
        counts.used("report")
    values = {}
    for hour in range(24):
        time.now = 48 + hour
        values[hour] = counts.priority("report")
    in_order = [values[(9 + n) % 24] for n in range(24)]  # from nine o'clock on to eight
    assert in_order == sorted(in_order) and len(set(in_order)) == 24
    assert values[9] == 0 and values[8] > 0.75


def test_unknown_and_even_items_are_neutral():
    counts, time = daily()
    assert counts.priority("unknown") == 0.0 and len(counts) == 0
    for hour in range(24 * 3):
        time.now = hour
        counts.used("always")
    for hour in range(24):
        time.now = hour
        assert counts.priority("always") == 0.0


def test_few_uses_say_less_than_many():
    counts, _ = daily()
    counts.used("once")
    for _ in range(20):
        counts.used("often")
    assert 0 < counts.priority("once") < 0.35 < 0.85 < counts.priority("often")


def test_the_ranking_adds_the_season_to_the_decay():
    counts, time = daily()
    last_used = {}
    for hour, name in ((3, "at three"), (12, "at noon"), (20, "at eight")):
        time.now = last_used[name] = hour
        for _ in range(5):
            counts.used(name)
    last_used["unknown"] = 22
    time.now = 26
    by_season = counts.ranked(last_used, half_life=0.5)
    assert by_season == ["at three", "at noon", "at eight", "unknown"]
    assert counts.ranked(last_used, half_life=1e9)[-1] == "unknown"
    time.now = 28  # three o'clock has passed
    assert counts.ranked(last_used, half_life=0.5)[0] == "at noon"
    decay = baseline.ranked_by_decay(last_used, 26, half_life=0.5)
    assert decay == ["unknown", "at eight", "at noon", "at three"]
    assert counts.ranked({}, half_life=1) == [] and len(counts) == 3


def test_without_habits_the_order_is_that_of_the_last_use():
    pick = random.Random(3)
    counts, time = daily()
    last_used = {f"item {n}": pick.uniform(-5000, 100) for n in range(50)}
    time.now = 90  # some uses lie in the future: another clock ran ahead
    expected = sorted(last_used, key=last_used.__getitem__, reverse=True)
    assert counts.ranked(last_used, half_life=0.1) == expected
    assert baseline.ranked_by_decay(last_used, 90, half_life=0.1) == expected


def test_a_habit_that_ends_does_not_keep_its_place():
    counts, time = daily()
    for day in range(10):
        time.now = day * 24 + 8
        counts.used("report")
    last_used = {"report": time.now}
    places = []
    for hour in range(time.now + 1, time.now + 30):
        time.now = last_used[f"note {hour}"] = hour
        places.append(counts.ranked(last_used, half_life=2).index("report"))
    assert max(places[:23]) < 10  # kept from day to day
    assert places[24] > 20  # the time has passed without a use


def test_old_habits_fade():
    counts, time = daily()
    for _ in range(255):
        counts.used("item")
    time.now = 12
    for _ in range(600):
        counts.used("item")
    held = counts._counts["item"]
    assert held[0] < held[12] <= 255 and len(held) == 24
    assert held[0] <= 255 // 4


def test_the_number_of_items_is_bounded_and_the_longest_unused_goes():
    counts, _ = daily(max_items=3)
    for name in ("a", "b", "c", "a", "d"):
        counts.used(name)
    assert len(counts) == 3 and set(counts._counts) == {"a", "c", "d"}
    assert counts.priority("b") == 0.0
    for number in range(500):
        counts.used(number)
        counts.priority(number)
        assert len(counts) == 3 >= len(counts._lowest)


@pytest.mark.parametrize("wrong", [-1, 24, 100])
def test_a_slot_out_of_range_is_an_error_and_counts_nothing(wrong):
    counts = SeasonalCounts(24, lambda now: wrong)
    for call in (
        lambda: counts.used("a"),
        lambda: counts.priority("a"),
        lambda: counts.ranked({"a": 0}, 1),
    ):
        with pytest.raises(ValueError, match="slot returned"):
            call()
    assert len(counts) == 0


def test_impossible_settings_are_refused():
    for options in ({"slots": 1}, {"slots": 24, "max_items": 0}):
        with pytest.raises(ValueError, match="slots"):
            SeasonalCounts(slot=int, **options)
    for half_life in (0, -1):
        with pytest.raises(ValueError, match="half_life"):
            daily()[0].ranked({}, half_life)


def test_threads_lose_no_count():
    counts, _ = daily()
    start = threading.Barrier(4)

    def use():
        start.wait(5)
        for _ in range(50):
            counts.used("item")
            counts.ranked({"item": 0, "other": 0}, 1)

    threads = [threading.Thread(target=use) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    assert counts._counts["item"][0] == 200


def test_more_hits_on_a_periodic_trace_and_the_same_values():
    trace = benchmark.make(8, 5)
    decay, season = (variant.run(trace) for variant in benchmark.SUITE.variants)
    assert decay.answers == season.answers
    assert season.hits > decay.hits


def test_without_a_pattern_little_is_lost():
    pick = random.Random(1)
    trace = benchmark.Trace([(n / 20, f"p{pick.randrange(60)}") for n in range(2000)], 40)
    decay, season = (variant.run(trace) for variant in benchmark.SUITE.variants)
    assert decay.answers == season.answers and season.hits > 0.9 * decay.hits
