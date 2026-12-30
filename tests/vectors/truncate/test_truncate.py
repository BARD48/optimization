import math
import random
import sys

import pytest

from velopt.vectors.truncate import baseline, truncate


def test_a_prefix_is_cut_and_has_length_one():
    pick = random.Random(1)
    for size in (1, 2, 5, 64):
        vector = [pick.gauss(0, 1) for _ in range(size)]
        for dims in {1, size // 2 or 1, size}:
            result = truncate(vector, dims)
            expected = baseline.truncate(vector, dims)
            assert len(result) == dims
            assert math.isclose(math.hypot(*result), 1, rel_tol=1e-14)
            assert all(
                math.isclose(a, b, rel_tol=1e-12) for a, b in zip(result, expected, strict=True)
            )


@pytest.mark.parametrize("size", [5e-324, 1e-310, 1e-200, 1e200, sys.float_info.max])
def test_extreme_values(size):
    result = truncate([size, -size, 0.0, size], 3)
    half = math.sqrt(0.5)
    assert result == pytest.approx([half, -half, 0.0], rel=1e-14)


def test_nothing_is_cut_unless_asked():
    vector = [3, 4.0, 0.0]
    result = truncate(vector, None)
    assert result == [3.0, 4.0, 0.0] and result is not vector
    assert all(type(value) is float for value in result)
    assert truncate([0.0], None) == [0.0] and truncate([], None) == []
    with pytest.raises(TypeError):
        truncate(vector)


def test_without_scaling():
    assert truncate([3, 4, 5], 2, renormalize=False) == [3.0, 4.0]
    assert truncate([0.0, 4.0], 1, renormalize=False) == [0.0]


@pytest.mark.parametrize("dims", [4, 100, 0, -1, True, 2.0, "2"])
def test_a_wrong_number_of_components(dims):
    with pytest.raises(ValueError):
        truncate([1.0, 2.0, 3.0], dims)


def test_an_empty_vector_has_nothing_to_keep():
    with pytest.raises(ValueError, match="cannot keep 1 of 0"):
        truncate([], 1)


def test_a_prefix_without_direction():
    with pytest.raises(ValueError, match="first 2 components are all zero"):
        truncate([0.0, -0.0, 1.0], 2)


def test_values_that_are_not_finite():
    for bad in (math.nan, math.inf, -math.inf):
        for renormalize in (True, False):
            with pytest.raises(ValueError, match="NaN or infinite"):
                truncate([1.0, bad, 1.0], 2, renormalize=renormalize)
        assert truncate([2.0, bad], 1) == [1.0]
    with pytest.raises(ValueError, match="too large"):
        truncate([1.0, 10**400], 2)


def test_the_vector_is_not_changed():
    vector = (3.0, 4.0, 5.0)
    assert truncate(vector, 2) == [0.6, 0.8] and vector == (3.0, 4.0, 5.0)
