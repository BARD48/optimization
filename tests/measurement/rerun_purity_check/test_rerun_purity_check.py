import pytest

from velopt.measurement import check_rerun
from velopt.measurement.rerun_purity_check import baseline, run_order
from velopt.measurement.rerun_purity_check.example import PAGES, Cleaner, clean_without_memory


def test_a_planted_memory_is_found_and_a_clean_function_passes():
    leaking = check_rerun(Cleaner(), PAGES)
    assert not leaking.pure and leaking.first != leaking.later
    clean = check_rerun(clean_without_memory, PAGES)
    assert clean.pure and clean.runs == 2 * len(PAGES)
    assert clean.reference == tuple(repr(clean_without_memory(p)) for p in PAGES)


def test_the_first_differing_input_and_its_predecessor_are_named():
    calls: list[str] = []
    order = run_order(4, seed=3)
    target = order[2]

    def function(name):
        calls.append(name)
        # Goes wrong once the input before it in the second pass has run again.
        return name == "abcd"[target] and calls.count("abcd"[order[1]]) == 2

    report = check_rerun(function, list("abcd"), seed=3)
    assert (report.differs, report.previous) == (target, order[1])
    assert report.runs == 4 + 3 and f"input {target}" in str(report)


def test_the_predecessor_of_the_first_run_of_the_second_pass_is_the_last_of_the_first():
    order = run_order(3, seed=0)
    seen: list[int] = []
    report = check_rerun(lambda n: seen.append(n) or seen.count(n), [0, 1, 2], seed=0)
    assert (report.differs, report.previous) == (order[0], 2)


def test_an_order_dependent_state_is_found_by_another_order():
    last = [None]

    def function(value):
        before, last[0] = last[0], value
        return (value, before == "a")

    assert not check_rerun(function, ["a", "b", "c"]).pure


@pytest.mark.parametrize("count", [1, 2, 3, 10])
def test_the_second_order_is_seeded_and_another_one(count):
    for seed in range(20):
        order = run_order(count, seed)
        assert sorted(order) == list(range(count)) and order == run_order(count, seed)
        if count > 1:
            assert order != list(range(count))


def test_failing_only_the_second_time_is_a_difference():
    seen = set()

    def once_only(value):
        if value in seen:
            raise KeyError(value)
        seen.add(value)
        return value

    report = check_rerun(once_only, [1])
    assert report.later == ("raised", "KeyError")

    def always(_):
        raise ValueError("bad")

    assert check_rerun(always, [1, 2]).pure


def test_a_function_that_changes_its_input_is_not_mistaken_for_one_with_state():
    def pops(items):
        return items.pop()

    assert check_rerun(pops, [[1, 2]]).pure


def test_a_digest_decides_what_is_compared():
    calls = []

    def stamped(value):
        calls.append(1)
        return {"value": value, "call": len(calls)}

    assert not check_rerun(stamped, [1]).pure
    assert check_rerun(stamped, [1], digest=lambda r: r["value"]).pure


def test_no_inputs():
    assert check_rerun(len, []).pure


@pytest.mark.slow
def test_one_clean_process_per_input_sees_nothing():
    report = baseline.check_once(Cleaner(), PAGES[:2])
    assert report.pure and report.reference == (repr(PAGES[0]), repr(PAGES[1]))
