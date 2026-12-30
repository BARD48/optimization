import math
import random

import pytest

from velopt.measurement.tie_aware_equality import same_ranking
from velopt.measurement.tie_aware_equality.baseline import equal_lists
from velopt.measurement.tie_aware_equality.benchmark import SUITE

EXPECTED = [("a", 9.0), ("b", 7.0), ("c", 7.0), ("d", 5.0), ("e", 5.0), ("f", 5.0), ("g", 1.0)]


def ranked(text):
    """Rows from ids, each with the score it has in EXPECTED."""
    scores = dict(EXPECTED)
    return [(key, scores[key]) for key in text]


@pytest.mark.parametrize("order", ["abcdefg", "acbdefg", "abcfedg", "acbefdg"])
def test_ties_may_come_in_any_order(order):
    assert same_ranking(EXPECTED, ranked(order))
    assert equal_lists(EXPECTED, ranked(order)) is (order == "abcdefg")


@pytest.mark.parametrize("order", ["bacdefg", "abdcefg", "abcdegf", "gfedcba"])
def test_a_row_at_the_wrong_rank_is_a_difference(order):
    match = same_ranking(EXPECTED, ranked(order))
    assert not match and match.rank == next(
        n
        for n, (x, y) in enumerate(zip("abbdddg", order, strict=True), 1)
        if dict(EXPECTED)[x] != dict(EXPECTED)[y]
    )


def test_the_first_difference_is_explained():
    match = same_ranking(EXPECTED, ranked("abdcefg"))
    assert match.reason == "rank 3: 'd' is not among ranks 2 to 3; 'c' is expected there"
    match = same_ranking(EXPECTED, [("a", 9.5), *ranked("bcdefg")])
    assert match.reason == "rank 1: 'a' has score 9.5 instead of 9" and match.rank == 1
    match = same_ranking(EXPECTED, ranked("abc"))
    assert match.reason == "3 rows instead of 7" and match.rank is None


def test_a_strange_row_is_a_difference_also_with_the_right_score():
    rows = ranked("abcdefg")
    rows[4] = ("x", 5.0)
    assert not same_ranking(EXPECTED, rows)
    assert not same_ranking(EXPECTED[:5], rows[:5])


@pytest.mark.parametrize("cut", ["abcd", "acbe", "abcf"])
def test_any_part_of_the_cut_group_will_do(cut):
    match = same_ranking(EXPECTED, ranked(cut), limit=4)
    assert match and match.unproven == ()


@pytest.mark.parametrize("cut", ["abdc", "abde", "abcg", "abfe"])
def test_the_groups_before_the_cut_must_be_complete(cut):
    assert not same_ranking(EXPECTED, ranked(cut), limit=4)


def test_a_known_group_at_the_cut_accepts_no_strangers():
    assert not same_ranking(EXPECTED, [*ranked("abc"), ("x", 5.0)], limit=4)


def test_when_both_were_cut_strangers_with_the_right_score_are_unproven():
    match = same_ranking(EXPECTED[:5], [*ranked("abcf"), ("x", 5.0)], limit=5)
    assert match and match.unproven == ("f", "x")
    assert not same_ranking(EXPECTED[:5], [*ranked("abcd"), ("x", 4.0)], limit=5)
    assert not same_ranking(EXPECTED[:5], [("a", 9.0), ("x", 7.0), *ranked("bde")], limit=5)


def test_a_limit_beyond_the_end_changes_nothing():
    assert same_ranking(EXPECTED, ranked("acbfedg"), limit=50)
    assert not same_ranking(EXPECTED, [*ranked("abcdef"), ("x", 1.0)], limit=50)
    assert same_ranking(EXPECTED, [], limit=0)


def test_tolerance():
    expected = [("a", 1.0), ("b", 0.5 + 1e-9), ("c", 0.5)]
    actual = [("a", 1.0 - 1e-9), ("c", 0.5), ("b", 0.5)]
    assert not same_ranking(expected, actual)
    assert same_ranking(expected, actual, tolerance=1e-8)


def test_distances_rise_instead_of_falling():
    rows = [("a", 0.1), ("b", 0.4), ("c", 0.4), ("d", 0.8)]
    assert same_ranking(rows, [rows[0], rows[2], rows[1], rows[3]])
    assert not same_ranking(rows, rows[::-1])


def test_empty_and_single():
    assert same_ranking([], []) and not same_ranking([], [("a", 1)])
    assert same_ranking([("a", 1)], [("a", 1)]) and not same_ranking([("a", 1)], [("b", 1)])


@pytest.mark.parametrize(
    ("expected", "actual", "options", "reason"),
    [
        ([("a", 1), ("a", 1)], [], {}, "'a' is twice in the expected"),
        ([], [("b", 2), ("a", 1), ("a", 0)], {}, "'a' is twice in the actual"),
        ([("a", math.nan)], [], {}, "not a finite number"),
        ([], [("a", math.inf)], {}, "not a finite number"),
        ([("a", 1), ("b", 3), ("c", 2)], [], {}, "order"),
        ([], [], {"limit": -1}, "negative"),
        ([], [], {"tolerance": -1}, "negative"),
    ],
)
def test_impossible_input_is_refused(expected, actual, options, reason):
    with pytest.raises(ValueError, match=reason):
        same_ranking(expected, actual, **options)


def test_random_ties_and_random_errors():
    pick = random.Random(6)
    for _ in range(300):
        size = pick.randrange(2, 40)
        scores = sorted((pick.randrange(6) for _ in range(size)), reverse=True)
        expected = [(number, float(score)) for number, score in enumerate(scores)]
        limit = pick.randrange(1, size + 1)
        full = sorted(expected, key=lambda row: (-row[1], pick.random()))
        actual = full[:limit]
        assert same_ranking(expected, actual, limit=limit)
        outside = [row for row in full[limit:] if row[1] < actual[-1][1]]
        if outside:  # a worse row pushes a better one out
            actual[pick.randrange(limit)] = pick.choice(outside)
            assert not same_ranking(expected, actual, limit=limit)


def test_the_benchmark_counts_false_alarms():
    pairs = SUITE.datasets["small"]()
    lists, groups = (variant.run(pairs) for variant in SUITE.variants)
    assert SUITE.equivalent(lists, groups) and True in lists.agreed and False in lists.agreed
    assert lists.false_alarms > 0.9 * lists.tied and groups.false_alarms == 0
