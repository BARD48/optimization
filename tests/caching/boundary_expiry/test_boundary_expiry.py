import random
import threading
from datetime import UTC, datetime, timedelta, timezone, tzinfo

import pytest

from velopt.caching.boundary_expiry import BoundaryCache, Ends, expires_at
from velopt.caching.boundary_expiry.benchmark import SUITE

HOUR = timedelta(hours=1)
NOON = datetime(2030, 6, 1, 12, tzinfo=UTC)


class Clock:
    def __init__(self, now=NOON):
        self.now = now

    def __call__(self):
        return self.now


class SummerTime(tzinfo):
    """UTC+1, and UTC+2 from 31 March 2030 02:00 to 27 October 2030 03:00 wall time."""

    def dst(self, moment):
        wall = moment.replace(tzinfo=None)
        begins, ends = datetime(2030, 3, 31, 2), datetime(2030, 10, 27, 3)
        if begins <= wall < begins + HOUR:  # skipped by the clocks
            return HOUR * moment.fold
        if ends - HOUR <= wall < ends:  # shown twice by the clocks
            return HOUR * (1 - moment.fold)
        return HOUR * (begins <= wall < ends)

    def utcoffset(self, moment):
        return HOUR + self.dst(moment)


def answer(value, *boundaries):
    def compute(ends):
        for boundary in boundaries:
            ends.at(boundary)
        return value

    return compute


def refuse(ends):
    raise AssertionError("the stored answer should have been used")


def test_the_earlier_of_lifetime_and_boundary_counts():
    assert expires_at(NOON, HOUR, []) == NOON + HOUR
    assert expires_at(NOON, HOUR, [NOON + 2 * HOUR]) == NOON + HOUR
    assert expires_at(NOON, HOUR, [NOON + HOUR / 2, NOON + HOUR / 4]) == NOON + HOUR / 4


def test_a_boundary_up_to_now_is_already_part_of_the_answer():
    tick = datetime.resolution
    assert expires_at(NOON, HOUR, [NOON, NOON - HOUR]) == NOON + HOUR
    assert expires_at(NOON, HOUR, [NOON + tick]) == NOON + tick


def test_an_entry_is_served_before_its_boundary_and_not_at_it():
    clock = Clock()
    cache = BoundaryCache(HOUR, clock=clock)
    boundary = NOON + timedelta(minutes=10)
    assert cache.get("a", answer("before", boundary)) == "before"
    clock.now = boundary - datetime.resolution
    assert cache.get("a", refuse) == "before"
    assert cache.end_of("a") == boundary
    clock.now = boundary
    assert cache.end_of("a") is None
    assert cache.get("a", answer("after", boundary)) == "after"
    assert cache.end_of("a") == boundary + HOUR


def test_without_a_boundary_the_lifetime_ends_an_entry():
    clock = Clock()
    cache = BoundaryCache(HOUR, clock=clock)
    cache.get("a", answer(1))
    clock.now += HOUR - datetime.resolution
    assert cache.get("a", refuse) == 1
    clock.now += datetime.resolution
    assert cache.get("a", answer(2)) == 2


@pytest.mark.parametrize("seed", range(8))
def test_no_answer_is_ever_wrong_on_random_schedules(seed):
    pick = random.Random(seed)
    zones = [timezone(timedelta(minutes=15 * pick.randint(-48, 48))) for _ in range(5)]
    changes = {
        key: sorted(
            (NOON + timedelta(minutes=pick.randint(0, 3000))).astimezone(pick.choice(zones))
            for _ in range(pick.randint(0, 12))
        )
        for key in range(6)
    }
    clock = Clock()
    cache = BoundaryCache(timedelta(hours=4), clock=clock)

    def truth(key):
        return sum(change <= clock.now for change in changes[key])

    computed = 0
    for _ in range(600):
        clock.now += timedelta(minutes=pick.choice((0, 1, 1, 7, 13)))
        key = pick.randrange(6)

        def compute(ends, key=key):
            nonlocal computed
            computed += 1
            order = pick.sample(changes[key], len(changes[key]))  # any order
            for change in order:
                ends.at(change)
            return truth(key)

        assert cache.get(key, compute) == truth(key)
    assert computed < 300


def test_both_hours_of_the_autumn_night_are_told_apart():
    zone = SummerTime()
    first = datetime(2030, 10, 27, 2, 30, tzinfo=zone)
    second = first.replace(fold=1)
    began = datetime(2030, 10, 26, 23, 0, tzinfo=UTC)
    assert first == second  # by wall time, which is why the cache does not compare it
    assert expires_at(began, 24 * HOUR, [second]) == datetime(2030, 10, 27, 1, 30, tzinfo=UTC)
    assert expires_at(began, 24 * HOUR, [second, first]) == datetime(
        2030, 10, 27, 0, 30, tzinfo=UTC
    )
    between = datetime(2030, 10, 27, 1, 0, tzinfo=UTC)
    assert expires_at(between, 24 * HOUR, [first, second]) == between + HOUR / 2


def test_a_clock_in_a_zone_adds_real_hours():
    zone = SummerTime()
    evening = datetime(2030, 3, 30, 22, 0, tzinfo=zone)
    assert expires_at(evening, 12 * HOUR, []) == datetime(2030, 3, 31, 9, 0, tzinfo=UTC)
    morning = datetime(2030, 3, 31, 9, 0, tzinfo=zone)  # 10 real hours later, not 11
    assert expires_at(evening, 12 * HOUR, [morning]) == datetime(2030, 3, 31, 7, 0, tzinfo=UTC)


def test_the_made_up_zone_agrees_with_the_real_one():
    zoneinfo = pytest.importorskip("zoneinfo")
    try:
        real = zoneinfo.ZoneInfo("Europe/Paris")
    except zoneinfo.ZoneInfoNotFoundError:
        pytest.skip("no time zone data here")
    pick, zone = random.Random(3), SummerTime()
    for _ in range(300):
        wall = datetime(2030, 1, 1) + timedelta(minutes=pick.randrange(525_000))
        wall = wall.replace(fold=pick.randrange(2))
        boundary, same = wall.replace(tzinfo=real), wall.replace(tzinfo=zone)
        now = datetime(2029, 12, 30, tzinfo=UTC)
        assert expires_at(now, 500 * 24 * HOUR, [boundary]) == same.astimezone(UTC)


def test_a_boundary_that_passes_during_the_computation_keeps_nothing():
    clock = Clock()
    cache = BoundaryCache(HOUR, clock=clock)

    def slow(ends):
        ends.at(NOON + timedelta(minutes=5))
        clock.now += timedelta(minutes=5)
        return "made of the time before"

    assert cache.get("a", slow) == "made of the time before"
    assert len(cache) == 0
    assert cache.get("a", answer("new")) == "new"


def test_a_later_dependency_brings_the_end_forward_and_never_back():
    clock = Clock()
    cache = BoundaryCache(3 * HOUR, clock=clock)
    cache.get("a", answer(1, NOON + 2 * HOUR))
    cache.shorten("a", NOON + HOUR)
    assert cache.end_of("a") == NOON + HOUR
    cache.shorten("a", NOON + 2 * HOUR)
    assert cache.end_of("a") == NOON + HOUR
    cache.shorten("unknown", NOON + HOUR)
    assert len(cache) == 1
    cache.shorten("a", NOON)  # already in effect
    assert cache.get("a", answer(2)) == 2


@pytest.mark.parametrize("minutes", [0, 30])
def test_a_later_dependency_reaches_an_answer_that_is_being_computed(minutes):
    cache = BoundaryCache(3 * HOUR, clock=Clock())
    boundary = NOON + timedelta(minutes=minutes)

    def compute(ends):
        cache.shorten("a", boundary)
        return "did not see it"

    assert cache.get("a", compute) == "did not see it"
    assert cache.end_of("a") == (boundary if minutes else None)
    assert cache._computing == {}


def test_an_error_reaches_the_caller_and_nothing_is_kept():
    cache = BoundaryCache(HOUR, clock=Clock())

    def broken(ends):
        raise OSError("away")

    with pytest.raises(OSError, match="away"):
        cache.get("a", broken)
    assert len(cache) == 0 and cache._computing == {}
    assert cache.get("a", answer(None)) is None
    assert cache.get("a", refuse) is None  # None is an answer like any other


def test_the_least_recently_used_entry_leaves_first():
    cache = BoundaryCache(HOUR, max_entries=2, clock=Clock())
    cache.get("a", answer(1))
    cache.get("b", answer(2))
    cache.get("a", refuse)
    cache.get("c", answer(3))
    assert cache.end_of("b") is None and cache.end_of("a") and len(cache) == 2


def test_wrong_arguments_are_refused():
    naive = datetime(2030, 6, 1, 13)
    with pytest.raises(ValueError, match="time zone"):
        Ends().at(naive)
    with pytest.raises(ValueError, match="time zone"):
        expires_at(naive, HOUR, [])
    with pytest.raises(ValueError, match="time zone"):
        BoundaryCache(HOUR, clock=lambda: naive).get("a", answer(1))
    with pytest.raises(ValueError, match="lifetime"):
        BoundaryCache(timedelta(0))
    with pytest.raises(ValueError, match="lifetime"):
        expires_at(NOON, -HOUR, [])
    with pytest.raises(ValueError, match="max_entries"):
        BoundaryCache(HOUR, max_entries=0)


def test_many_threads_get_right_answers():
    cache = BoundaryCache(HOUR, max_entries=8, clock=Clock())
    barrier, wrong = threading.Barrier(6), []

    def ask(seed):
        pick = random.Random(seed)
        barrier.wait(5)
        for _ in range(400):
            key = pick.randrange(16)
            if cache.get(key, answer(key * 2, NOON + HOUR / 2)) != key * 2:
                wrong.append(key)
            if key == 3:
                cache.shorten(key, NOON)

    threads = [threading.Thread(target=ask, args=(seed,)) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert not wrong and len(cache) <= 8 and cache._computing == {}


def test_only_the_boundaries_avoid_every_wrong_answer():
    day = SUITE.datasets["small"]()
    usual, short, bounded = (variant.run(day) for variant in SUITE.variants)
    assert all(bounded.right)
    assert usual.right.count(False) > short.right.count(False) > 0
    assert bounded.computed < short.computed
