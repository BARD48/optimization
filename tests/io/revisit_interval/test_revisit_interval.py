import dataclasses
import random

import pytest

from velopt.io.revisit_interval import RevisitPlanner, Visit
from velopt.io.revisit_interval.baseline import FixedPlanner
from velopt.io.revisit_interval.benchmark import _pages, simulate


def intervals(planner, visit, history):
    seen = []
    for changed in history:
        visit = planner.after(visit, visit.due, changed)
        seen.append(visit.interval)
    return seen


def test_longer_when_unchanged_shorter_when_changed():
    planner = RevisitPlanner(1, 100, grow=2, shrink=0.25)
    start = Visit("k", 8, 0)
    assert intervals(planner, start, [False, False, True, None, False]) == [16, 32, 8, 8, 16]


def test_the_limits_hold():
    planner = RevisitPlanner(2, 100)
    assert intervals(planner, Visit("k", 8, 0), [False] * 20)[-1] == 100
    assert intervals(planner, Visit("k", 8, 0), [True] * 20)[-1] == 2
    assert planner.first("k", 0, 0.1).interval == 2
    assert planner.first("k", 0, 1e9).interval == 100


def test_the_next_visit_is_counted_from_now():
    planner = RevisitPlanner(1, 100, spread=0)
    late = planner.after(Visit("k", 10, 50), 80, None)
    assert late == Visit("k", 10, 90)


def test_pauses_stay_within_their_bounds():
    planner, pick = RevisitPlanner(5, 50, spread=0.2), random.Random(1)
    for number in range(300):
        visit = planner.first(f"key-{number}", 1000, 20)
        assert 1000 <= visit.due < 1020
        for _ in range(20):
            now = visit.due
            visit = planner.after(visit, now, pick.choice([True, False, None]))
            assert 5 <= visit.interval <= 50
            least = max(5, visit.interval * 0.8)
            assert least - 1e-9 <= visit.due - now <= visit.interval + 1e-9


def test_new_pages_are_spread_evenly_and_always_the_same():
    planner = RevisitPlanner(1, 100)
    due = [planner.first(f"page-{number}", 0, 10).due for number in range(5000)]
    per_unit = [sum(int(at) == unit for at in due) for unit in range(10)]
    assert min(per_unit) > 400 and max(per_unit) < 600
    assert due == [planner.first(f"page-{number}", 0, 10).due for number in range(5000)]
    assert planner.first("page-0", 0, 10).due == pytest.approx(4.29709052)
    assert planner.first("ışık", 0, 10).due < 10


def test_pages_with_the_same_interval_drift_apart():
    planner = RevisitPlanner(1, 100, grow=1, spread=0.1)
    due = {planner.after(Visit(f"page-{n}", 100, 0), 0, False).due for n in range(100)}
    assert len(due) == 100 and max(due) - min(due) > 8


@pytest.mark.parametrize(
    "options",
    [
        {"shortest": 0},
        {"shortest": 11},
        {"grow": 0.9},
        {"shrink": 0},
        {"shrink": 1.1},
        {"spread": 1},
        {"spread": -0.1},
    ],
)
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        RevisitPlanner(**{"shortest": 1, "longest": 10, **options})


def test_nothing_is_changed_in_place():
    planner = RevisitPlanner(1, 10)
    visit = planner.first("k", 0, 5)
    planner.after(visit, 5, True)
    assert visit == planner.first("k", 0, 5)
    with pytest.raises(dataclasses.FrozenInstanceError):
        visit.due = 1


def test_fresher_copies_with_fewer_visits():
    pages = _pages(200)
    fixed = simulate(pages, FixedPlanner(24))
    planned = simulate(pages, RevisitPlanner(4, 14 * 24))
    assert planned.versions == fixed.versions == {page.key: versions_of(page) for page in pages}
    assert planned.visits < fixed.visits
    assert planned.mean_staleness < fixed.mean_staleness
    assert planned.most_in_one_hour < fixed.most_in_one_hour


def versions_of(page):
    return sum(at <= 60 * 24 for at in page.changes)
