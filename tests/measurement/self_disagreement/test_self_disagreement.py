import random
from itertools import combinations, product

import pytest

from velopt.measurement.self_disagreement import (
    Observable,
    Violation,
    baseline,
    compare_versions,
    same_order,
    same_set,
    same_value,
    within,
)
from velopt.measurement.self_disagreement.benchmark import simulate

ITEMS = [Observable("items", same_set, margin=0.05)]


def runs(*seeds, **options):
    return [simulate(seed, **options) for seed in seeds]


def answers(seed, chance, inputs=80, key="a"):
    """Each input answers 1 with its probability, else 0."""
    pick = random.Random(seed)
    return {i: {key: int(pick.random() < chance(i))} for i in range(inputs)}


@pytest.mark.parametrize(
    ("agreement", "a", "b", "expected"),
    [
        (same_set, [], [], 1.0),
        (same_set, [], [1], 0.0),
        (same_set, [1, 2], [2, 3], 1 / 3),
        (same_order, [], [], 1.0),
        (same_order, [1, 2, 3], [1, 3], 1 / 3),
        (same_value, None, None, 1.0),
        (within(0.5), 1.0, 1.5, 1.0),
        (within(0.5), 1.0, 1.6, 0.0),
        (within(0.5), None, 1.0, 0.0),
        (within(0.0), None, None, 1.0),
    ],
)
def test_agreements_including_the_empty_ones(agreement, a, b, expected):
    assert agreement(a, b) == pytest.approx(expected)


def test_the_means_equal_counting_all_pairs_of_runs():
    old, new = runs(1, 2, 3, inputs=25), runs(4, 5, inputs=25, lost=1)
    found = compare_versions(old, new, ITEMS, resamples=100).observables["items"]

    def mean(pairs):
        values = [1 - same_set(a[i]["items"], b[i]["items"]) for a, b in pairs for i in range(25)]
        return sum(values) / len(values)

    assert found.within_old == pytest.approx(mean(combinations(old, 2)))
    assert found.within_new == pytest.approx(mean(combinations(new, 2)))
    assert found.across == pytest.approx(mean(product(old, new)))
    assert found.excess == pytest.approx(found.across - found.within_old)


def test_equal_deterministic_systems_are_exactly_equal():
    one = simulate(1, noise=0.0)
    found = compare_versions([one, one], [one, one], [Observable("items", same_order, 0.0)])
    items = found.observables["items"]
    assert found.verdict == "pass" and not found.reasons
    assert (items.across, items.excess, items.excess_high, items.instability_high) == (0, 0, 0, 0)


def test_a_change_inside_of_the_noise_passes_and_a_loss_fails():
    old = runs(1, 2)
    same = compare_versions(old, runs(3, 4), ITEMS)
    worse = compare_versions(old, runs(3, 4, lost=2), ITEMS)
    assert same.verdict == "pass"
    assert worse.verdict == "fail" and worse.observables["items"].worst
    # One run each cannot tell them apart: it sees changes in both.
    assert baseline.changed_inputs(old[0], simulate(3))
    assert baseline.changed_inputs(old[0], simulate(3, lost=2))


def test_no_difference_is_rarely_called_a_failure_over_many_seeds():
    verdicts = [
        compare_versions(
            runs(4 * s, 4 * s + 1, inputs=30), runs(4 * s + 2, 4 * s + 3, inputs=30), ITEMS,
            resamples=200,
        ).verdict
        for s in range(60)
    ]  # fmt: skip
    assert verdicts.count("fail") <= 2 and verdicts.count("pass") >= 40


def test_a_less_stable_new_version_is_reported_although_across_looks_fine():
    # The old one answers 1 almost always on half of the inputs; the new one tosses a coin there.
    old = [answers(s, lambda i: 0.5 if i % 2 else 1.0) for s in (1, 2, 3)]
    new = [answers(s, lambda i: 0.5) for s in (4, 5, 6)]
    for run in old:
        for i in range(0, 80, 2):
            run[i]["a"] = 1
    found = compare_versions(old, new, [Observable("a", same_value, 0.15)])
    result = found.observables["a"]
    assert result.instability > 0.15
    assert found.verdict == "fail" and "less stable" in " ".join(found.reasons)


def test_a_new_version_that_loses_the_old_variety_passes():
    """The limit of the criterion: always one of the old version's answers is not seen."""
    old = [answers(s, lambda i: 0.5) for s in (1, 2, 3)]
    new = [{i: {"a": 1} for i in range(80)} for _ in range(3)]
    result = compare_versions(old, new, [Observable("a", same_value, 0.2)])
    assert result.verdict == "pass"
    assert result.observables["a"].instability < -0.3


def test_a_rule_that_must_never_break_is_exact_and_covers_excluded_inputs():
    old, new = runs(1, 2), runs(3, 4)
    new[1][7] = {"items": [*new[1][7]["items"], 99], "cut": True}
    found = compare_versions(
        old,
        new,
        ITEMS,
        never={"no item 99": lambda key, out: 99 in out["items"]},
        exclude=lambda key, out: "cut short" if out.get("cut") else None,
    )
    assert found.verdict == "fail"
    assert found.violations == (Violation("no item 99", "new", 1, 7),)
    assert found.excluded == {"cut short": 1} and found.excluded_only_new == 1
    assert found.used == 59 and found.inputs == 60


def test_too_many_exclusions_leave_it_undecided_even_if_the_rest_differs():
    old, new = runs(1, 2), runs(3, 4, lost=3)
    for key in range(10):
        del new[0][key]
    found = compare_versions(old, new, ITEMS)
    assert found.verdict == "undecided"
    assert found.excluded == {"not in every run": 10}


def test_too_few_inputs_are_undecided_and_none_at_all_too():
    assert (
        compare_versions(runs(1, 2, inputs=5), runs(3, 4, inputs=5), ITEMS).verdict == "undecided"
    )
    empty = compare_versions([{}, {}], [{}, {}], ITEMS)
    assert empty.verdict == "undecided" and not empty.observables


def test_the_same_seed_gives_the_same_report():
    old, new = runs(1, 2), runs(3, 4)
    assert compare_versions(old, new, ITEMS, seed=3) == compare_versions(old, new, ITEMS, seed=3)


@pytest.mark.parametrize(
    ("old", "observables"),
    [
        (runs(1), ITEMS),
        (runs(1, 2), []),
        (runs(1, 2), [*ITEMS, *ITEMS]),
        (runs(1, 2), [Observable("missing", same_set, 0.1)]),
        (runs(1, 2), [Observable("items", lambda a, b: 2.0, 0.1)]),
    ],
)
def test_wrong_input_is_refused(old, observables):
    with pytest.raises(ValueError):
        compare_versions(old, runs(3, 4), observables)


def test_wrong_margins_and_tolerances_are_refused():
    with pytest.raises(ValueError):
        Observable("a", same_set, -0.1)
    with pytest.raises(ValueError):
        within(-1)
