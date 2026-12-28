import math
import random

import pytest

from velopt.documents.resume_on_remainder import baseline, benchmark, process_with_remainder


def belongs(unit, result):
    return result == ("done", unit)


class Machine:
    """Processes units, notes what it was given, and goes wrong as it is told."""

    def __init__(self, bad=(), trouble=0.0, seed=0, limit=math.inf, kind=None):
        self.bad, self.trouble, self.limit, self.kind = set(bad), trouble, limit, kind
        self.pick = random.Random(seed)
        self.regions = []

    def __call__(self, region):
        self.regions.append(list(region))
        kind = self.kind or self.pick.choice(["repeat", "stop", "skip", "error"])
        results = []
        for count, unit in enumerate(region):
            if unit in self.bad or count >= self.limit or self.pick.random() < self.trouble:
                if kind == "error":
                    raise OSError(unit)
                if kind == "repeat":
                    return results + [("done", region[0] - 1)] * (len(region) - count)
                if kind == "skip":
                    return results + [("done", other) for other in region[count + 1 :]]
                return results
            results.append(("done", unit))
        return results


def check_books(result, count, machine):
    """No gap, no overlap, nothing sent again, and the numbers are those of the machine."""
    assert sorted([*result.done, *result.failed, *result.rest]) == list(range(count))
    assert list(result.done) == sorted(result.done)
    assert all(result.done[index] == ("done", index) for index in result.done)
    assert result.runs == len(machine.regions)
    assert result.units_sent == sum(map(len, machine.regions))
    assert result.complete == (len(result.done) == count)
    settled = 0
    for region in machine.regions:
        assert region == list(range(region[0], region[-1] + 1))
        assert region[0] >= settled  # never before a unit that has been the start already
        settled = region[0]


def test_random_faults_leave_no_gap_and_no_overlap():
    pick = random.Random(1)
    for seed in range(400):
        count = pick.randrange(1, 60)
        bad = pick.sample(range(count), k=min(count, pick.choice([0, 0, 1, 3])))
        machine = Machine(bad, pick.choice([0, 0.02, 0.2]), seed, pick.choice([5, 17, math.inf]))
        result = process_with_remainder(range(count), machine, belongs, max_runs=1000)
        check_books(result, count, machine)
        assert not result.rest and set(bad) <= set(result.failed)
        if not machine.trouble:
            assert set(result.failed) == set(bad)


def test_a_sound_run_is_the_only_one():
    machine = Machine()
    result = process_with_remainder(range(30), machine, belongs)
    check_books(result, 30, machine)
    assert (result.runs, result.units_sent, result.error, result.complete) == (1, 30, None, True)
    assert result == baseline.process_again(range(30), Machine(), belongs)


@pytest.mark.parametrize("kind", ["repeat", "stop", "skip"])
def test_the_next_run_begins_at_the_first_wrong_result(kind):
    machine = Machine(limit=12, kind=kind)
    result = process_with_remainder(range(30), machine, belongs)
    assert [(region[0], region[-1]) for region in machine.regions] == [(0, 29), (12, 29), (24, 29)]
    assert result.complete


def test_a_bad_unit_is_found_by_halving_and_costs_the_others_little():
    machine = Machine(bad=[40], kind="stop")
    result = process_with_remainder(range(100), machine, belongs)
    check_books(result, 100, machine)
    assert list(result.failed) == [40] and not result.rest
    sizes = [len(region) for region in machine.regions]
    assert sizes == [100, 60, 30, 15, 8, 4, 2, 1, 59]


def test_a_region_that_is_too_long_becomes_shorter():
    def heavy(region):  # nothing at all for more than ten units
        regions.append(len(region))
        return [("done", unit) for unit in region] if len(region) <= 10 else []

    regions = []
    result = process_with_remainder(range(64), heavy, belongs)
    assert result.complete and max(regions[4:]) <= 16 and result.runs < 20
    assert result.units_sent < 64 * 5


@pytest.mark.parametrize("kind", ["nothing", "error"])
def test_a_single_unit_gets_two_chances(kind):
    calls = []

    def second_time(region):
        calls.append(region)
        if len(calls) == 1:
            if kind == "error":
                raise OSError("not now")
            return []
        return [("done", unit) for unit in region]

    result = process_with_remainder([0], second_time, belongs)
    assert result.complete and result.runs == 2
    assert (result.error is None) == (kind == "nothing")

    never = process_with_remainder([0], Machine(bad=[0]), belongs)
    assert list(never.failed) == [0] and never.runs == 2 and not never.complete


def test_the_error_of_a_unit_is_reported_with_it():
    def break_at_three(region):
        for unit in region:
            if unit == 3:
                raise OSError("unit 3")
            yield "done", unit

    result = process_with_remainder(range(6), break_at_three, belongs)
    assert str(result.failed[3]) == "unit 3" == str(result.error)
    assert list(result.done) == [0, 1, 2, 4, 5]  # the results before the error are kept


@pytest.mark.parametrize("max_runs", [1, 2, 3, 7])
def test_the_runs_are_limited_and_the_rest_is_named(max_runs):
    machine = Machine(limit=2, kind="stop")
    result = process_with_remainder(range(20), machine, belongs, max_runs=max_runs)
    check_books(result, 20, machine)
    assert result.runs == max_runs and result.rest == range(2 * max_runs, 20)

    def broken(region):
        raise OSError("no service")

    result = process_with_remainder(range(1000), broken, belongs, max_runs=max_runs)
    assert result.rest == range(1000) and str(result.error) == "no service"


def test_a_generator_is_stopped_at_the_first_wrong_result():
    made, closed = [], []

    def lost(region):
        try:
            for count, unit in enumerate(region):
                made.append(unit)
                yield "done", unit if count < 3 else -1
        finally:
            closed.append(region[0])

    result = process_with_remainder(range(9), lost, belongs)
    assert result.complete and closed == [0, 3, 6]
    assert made == [0, 1, 2, 3, 3, 4, 5, 6, 6, 7, 8]


def test_more_results_than_units_are_ignored():
    result = process_with_remainder(
        range(3), lambda region: [("done", unit) for unit in range(9)], belongs
    )
    assert result.complete and len(result.done) == 3


def test_errors_of_the_check_and_interrupts_pass_through():
    def careless(unit, result):
        raise KeyError(unit)

    def interrupted(region):
        raise KeyboardInterrupt

    with pytest.raises(KeyError):
        process_with_remainder(range(3), Machine(), careless)
    with pytest.raises(KeyboardInterrupt):
        process_with_remainder(range(3), interrupted, belongs)


def test_nothing_to_do_and_no_runs_allowed():
    result = process_with_remainder([], Machine(), belongs)
    assert result.complete and result.runs == 0 and result.done == {}
    with pytest.raises(ValueError, match="max_runs"):
        process_with_remainder([], Machine(), belongs, max_runs=0)


def test_the_baseline_gives_all_or_nothing():
    result = baseline.process_again(range(5), Machine(bad=[3]), belongs, max_runs=4)
    assert result.done == {} and result.rest == range(5) and result.units_sent == 20


def test_fewer_pages_are_processed_in_the_benchmark():
    work = benchmark.make(5, 12)
    again, rest = (variant.run(work) for variant in benchmark.SUITE.variants)
    assert benchmark.SUITE.equivalent(again, rest)
    pages = [benchmark.SUITE.observe(one)["pages_processed"] for one in (again, rest)]
    assert 60 <= pages[1] < pages[0]
