import math
import sys

import pytest

from experiments.vectors.numpy_normalize import baseline, normalize_with_numpy
from velopt.bench.data import vectors


@pytest.fixture(autouse=True)
def _numpy():
    pytest.importorskip("numpy")


def close(expected, result):
    return len(expected) == len(result) and all(
        math.isclose(a, b, rel_tol=1e-12)
        for x, y in zip(expected, result, strict=True)
        for a, b in zip(x, y, strict=True)
    )


def test_the_result_is_that_of_the_baseline_within_the_tolerance():
    for count, size in ((1, 1), (3, 7), (20, 300)):
        batch = vectors(count, size)
        result = normalize_with_numpy(batch)
        assert close(baseline.normalize_pure(batch), result)
        assert all(type(value) is float for row in result for value in row)


def test_extreme_vectors():
    huge = sys.float_info.max / 4
    batch = [[huge, -huge], [1e-200, 1e-200], [5e-324, 0.0], [1e-310, 1e-310]]
    half = math.sqrt(0.5)
    assert normalize_with_numpy(batch) == pytest.approx(
        [
            pytest.approx(row, rel=1e-12)
            for row in [[half, -half], [half, half], [1, 0], [half, half]]
        ]
    )


def test_zeros_and_nothing():
    result = normalize_with_numpy([[0.0, -0.0], [0.0, 2.0]])
    assert result == [[0.0, 0.0], [0.0, 1.0]] and math.copysign(1, result[0][1]) == -1
    assert normalize_with_numpy([]) == [] and normalize_with_numpy([[], []]) == [[], []]


def test_integers():
    assert close([[0.6, 0.8]], normalize_with_numpy([[3, 4]]))


@pytest.mark.parametrize(
    "batch",
    [
        [[1.0], [1.0, 2.0]],
        [[math.nan]],
        [[1.0, math.inf]],
        [["1.0"]],
        [[True]],
        [1.0, 2.0],
        [[None]],
        [[10**400]],
    ],
)
def test_what_is_refused(batch):
    with pytest.raises(ValueError):
        normalize_with_numpy(batch)


def test_the_input_is_not_changed():
    batch = [[3.0, 4.0]]
    normalize_with_numpy(batch)
    assert batch == [[3.0, 4.0]]
