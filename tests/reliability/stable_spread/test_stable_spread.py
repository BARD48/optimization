import random
from collections import Counter

import pytest

from velopt.reliability.stable_spread import baseline, next_run, spread_offset

NAMES = [f"job-{number}" for number in range(20_000)]


def test_known_places_never_move():
    """The same on every machine: a change of these numbers would move every job of every user."""
    assert [spread_offset(name, 86_400) for name in ("a", "b", "job-1", "ü", "")] == [
        64084,
        33087,
        33644,
        75954,
        21660,
    ]
    assert spread_offset("a", 86_400, salt="mail") != spread_offset("a", 86_400)


@pytest.mark.parametrize("names", [NAMES, [f"{number:08}" for number in range(20_000)]])
def test_many_names_are_spread_evenly(names):
    buckets = Counter(spread_offset(name, 50) for name in names)
    assert set(buckets) == set(range(50))
    expected = len(names) / 50
    chi_square = sum((count - expected) ** 2 / expected for count in buckets.values())
    assert chi_square < 85.4  # 49 degrees of freedom: chance exceeds this once in a thousand
    assert max(buckets.values()) < 1.25 * expected


def test_another_salt_gives_unrelated_places():
    pairs = [(spread_offset(n, 10), spread_offset(n, 10, salt="x")) for n in NAMES[:5000]]
    assert 0.07 < sum(a == b for a, b in pairs) / len(pairs) < 0.13
    assert spread_offset("bc", 10**15, salt="a") != spread_offset("c", 10**15, salt="ab")


@pytest.mark.parametrize("period", [1, 2, 7, 60, 3600, 10**15, 2**70])
def test_the_place_lies_within_the_period(period):
    assert all(0 <= spread_offset(name, period) < period for name in NAMES[:300])


def test_the_next_run_is_later_and_at_most_a_period_away():
    pick = random.Random(1)
    for _ in range(3000):
        name, period = pick.choice(NAMES), pick.choice([1, 2, 60, 3600, 86_400])
        now = pick.choice([pick.uniform(-1e6, 2e9), pick.randrange(2 * 10**9)])
        due = next_run(name, period, now)
        assert now < due <= now + period
        assert due % period == spread_offset(name, period)
        # Whoever asks at any time before that gets the same answer.
        assert next_run(name, period, due - 0.25) == due
        assert next_run(name, period, due) == due + period


def test_a_changed_period_keeps_the_relative_place_and_waits_at_most_the_new_one():
    now = 1_700_000_123.4
    for name in NAMES[:500]:
        old, new = spread_offset(name, 3600) / 3600, spread_offset(name, 600) / 600
        assert abs(old - new) <= 1 / 600
        assert now < next_run(name, 600, now) <= now + 600


def test_the_usual_way_starts_all_together():
    assert {baseline.next_run(name, 60, 125.5) for name in NAMES} == {180}
    assert baseline.next_run("a", 60, 180) == 240


@pytest.mark.parametrize("period", [0, -1])
def test_a_period_must_be_positive(period):
    with pytest.raises(ValueError):
        spread_offset("a", period)
    with pytest.raises(ValueError):
        next_run("a", period, 0)
