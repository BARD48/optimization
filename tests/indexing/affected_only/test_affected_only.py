import json
import random

import pytest

from velopt.indexing.affected_only import DependencyMap, affected_jobs, baseline, benchmark


def everything_used_by(paths, uses):
    """What a job depends on, found forwards and slowly: the other direction than the code."""
    found = set(paths)
    while True:
        more = {used for path in found for used in uses[path]} - found
        if not more:
            return found
        found |= more


def test_random_maps_with_circles():
    pick = random.Random(3)
    for _ in range(150):
        names = [f"f{n}" for n in range(pick.randint(1, 25))]
        uses = {name: pick.choices(names, k=pick.randint(0, 2)) for name in names}
        jobs = {f"job{n}": pick.choices(names, k=pick.randint(1, 3)) for n in range(8)}
        changed = pick.choices(names, k=pick.randint(0, 3))
        expected = tuple(
            job for job, own in jobs.items() if everything_used_by(own, uses) & set(changed)
        )
        chosen = affected_jobs(changed, DependencyMap(uses, jobs))
        assert chosen.jobs == expected and not chosen.full


SMALL = DependencyMap(
    uses={"a": [], "b": ["a"], "c": ["b", "d"], "d": ["c"], "e": []},
    jobs={"one": ["b"], "two": ["c"], "three": ["e"]},
)


@pytest.mark.parametrize(
    ("changed", "jobs"),
    [
        (["a"], ("one", "two")),
        (["d"], ("two",)),
        (["c"], ("two",)),
        (["e", "e"], ("three",)),
        ([], ()),
        (["./a"], ("one", "two")),
    ],
)
def test_small_cases(changed, jobs):
    chosen = affected_jobs(changed, SMALL)
    assert (chosen.jobs, chosen.full) == (jobs, False)


def test_backslashes_are_understood():
    paths = DependencyMap({"src/a.py": [], "src/b.py": []}, {"a": ["src/a.py"], "b": ["src/b.py"]})
    assert affected_jobs([".\\src\\a.py"], paths).jobs == ("a",)


@pytest.mark.parametrize("changed", [["unknown"], ["a", "new"], None])
def test_what_is_unknown_selects_everything(changed):
    chosen = affected_jobs(changed, SMALL)
    assert chosen.full and chosen.jobs == ("one", "two", "three") and chosen.reason


def test_a_deleted_path_affects_its_users_while_the_map_still_knows_it():
    assert affected_jobs(["a"], SMALL).jobs == ("one", "two")
    rebuilt = DependencyMap({"b": [], "e": []}, {"one": ["b"], "three": ["e"]})
    assert affected_jobs(["a"], rebuilt).full
    dangling = DependencyMap({"b": ["a"], "e": []}, {"one": ["b"], "three": ["e"]})
    assert affected_jobs(["e"], dangling).full  # the map contradicts itself


@pytest.mark.parametrize(
    ("uses", "jobs", "word"),
    [
        ({}, {"one": ["b"]}, "uses"),
        ({"a": []}, {}, "jobs"),
        (None, {"one": ["a"]}, "uses"),
        ({"a": []}, ["one"], "jobs"),
        ({"a": ["gone"]}, {"one": ["a"]}, "gone"),
        ({"a": []}, {"one": ["gone"]}, "gone"),
        ({"a": []}, {"one": []}, "no path"),
        ({"a": "a"}, {"one": ["a"]}, "list"),
        ({"a": None}, {"one": ["a"]}, "list"),
        ({"a": []}, {"one": 5}, "list"),
        ({"a": [None]}, {"one": ["a"]}, "None"),
    ],
)
def test_a_damaged_map_selects_everything(uses, jobs, word):
    damaged = DependencyMap(uses, jobs)
    assert any(word in problem for problem in damaged.problems())
    chosen = affected_jobs(["a"], damaged)
    assert chosen.full and chosen.reason.startswith("the map cannot be used")
    assert chosen.jobs == (tuple(jobs) if isinstance(jobs, dict) else ())


def test_a_map_may_come_from_json():
    loaded = json.loads(json.dumps({"uses": dict(SMALL.uses), "jobs": dict(SMALL.jobs)}))
    assert DependencyMap(**loaded).problems() == []


def test_a_full_run_by_number():
    full = [affected_jobs(["e"], SMALL, runs_since_full=n, full_every=3).full for n in range(5)]
    assert full == [False, False, True, True, True]
    assert affected_jobs(["e"], SMALL, full_every=1).full


@pytest.mark.parametrize(("age", "full"), [(0, False), (99.9, False), (100, True), (None, True)])
def test_a_full_run_by_age(age, full):
    assert affected_jobs(["e"], SMALL, seconds_since_full=age, full_after=100).full is full


def test_impossible_settings_are_refused():
    with pytest.raises(ValueError, match="full_every"):
        affected_jobs([], SMALL, full_every=0)
    with pytest.raises(ValueError, match="full_after"):
        affected_jobs([], SMALL, full_after=-1)


def test_the_results_are_those_of_running_everything():
    project = benchmark.make(80, 25, 12, 1)
    everything, affected = (variant.run(project) for variant in benchmark.SUITE.variants)
    assert everything.history == affected.history
    assert len(set(everything.history)) > 1
    assert affected.jobs_run < everything.jobs_run
    assert baseline.all_jobs(["a"], SMALL).jobs == ("one", "two", "three")
