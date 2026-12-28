import math
import random

import pytest

from velopt.indexing.threshold_prune import BoundError, ScorePart, baseline, score_above


def table_part(name, values, maximum=None):
    return ScorePart(name, max(values) if maximum is None else maximum, values.__getitem__)


def test_the_result_is_that_of_full_scoring():
    pick = random.Random(8)
    for _ in range(200):
        count = pick.randrange(20)
        parts = [
            table_part(f"part {n}", [pick.uniform(-3, 5) for _ in range(20)], maximum=5.0)
            for n in range(pick.randrange(5))
        ]
        threshold = pick.uniform(-10, 15)
        items = range(count)
        assert score_above(items, parts, threshold) == baseline.score_above(items, parts, threshold)


def test_a_threshold_hit_exactly_survives_rounding():
    """Tenths have no exact binary form: a bound without a margin would lose such items."""
    pick = random.Random(9)
    for _ in range(500):
        values = [[pick.randrange(10) / 10] for _ in range(6)]
        parts = [table_part(f"part {n}", column) for n, column in enumerate(values)]
        total = 0.0
        for column in values:
            total += column[0]
        assert score_above([0], parts, total) == [(0, total)]
        assert score_above([0], parts, math.nextafter(total, math.inf)) == []


def test_late_parts_are_computed_only_where_they_can_matter():
    asked = []

    def slow(item):
        asked.append(item)
        return 1.0

    parts = [ScorePart("cheap", 10.0, float), ScorePart("slow", 2.0, slow)]
    found = score_above(range(11), parts, 9.0)
    assert asked == [7, 8, 9, 10]
    assert [hit.item for hit in found] == [8, 9, 10] and found[0].score == 9.0


def test_penalties_count_as_parts():
    parts = [
        ScorePart("points", 5.0, lambda item: item),
        ScorePart("penalty", 0.0, lambda item: -4.0 if item == 4 else 0.0),
        ScorePart("fee", -1.0, lambda item: -1.0),
    ]
    assert [hit.item for hit in score_above([2, 3, 4, 5], parts, 2.0)] == [3, 5]


@pytest.mark.parametrize("value", [1.5, math.inf, math.nan])
def test_a_part_above_its_maximum_is_an_error(value):
    parts = [ScorePart("bonus", 1.0, lambda item: value)]
    with pytest.raises(BoundError, match="'bonus' gave"):
        score_above([1], parts, 0.0)


def test_numbers_that_are_not_finite_are_refused():
    with pytest.raises(ValueError, match="'endless'"):
        score_above([], [ScorePart("endless", math.inf, float)], 0.0)
    with pytest.raises(ValueError, match="threshold"):
        score_above([], [], math.nan)


def test_empty_input_streams_and_no_parts():
    assert score_above([], [ScorePart("a", 1.0, float)], 0.0) == []
    assert score_above(iter([1, 1]), [ScorePart("a", 1.0, float)], 1.0) == [(1, 1.0), (1, 1.0)]
    assert score_above(["x"], [], 0.0) == [("x", 0.0)]
    assert score_above(["x"], [], 0.1) == []
