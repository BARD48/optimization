import math
import random
import sys
from decimal import Decimal, localcontext

import pytest

from velopt.vectors.normalize_batch import baseline, normalize, normalize_batch

TINY = 5e-324
HUGE = sys.float_info.max


def exact(vector):
    """The normalised vector, computed in 60 decimal digits and rounded once."""
    with localcontext() as context:
        context.prec = 60
        context.Emin, context.Emax = -10_000, 10_000
        norm = sum(Decimal(value) ** 2 for value in vector).sqrt()
        return [float(Decimal(value) / norm) for value in vector]


def close(expected, result):
    return len(expected) == len(result) and all(
        math.isclose(a, b, rel_tol=1e-12, abs_tol=TINY)
        for a, b in zip(expected, result, strict=True)
    )


def test_random_vectors_are_as_the_reference():
    pick = random.Random(1)
    for size in (1, 2, 3, 10, 300):
        for scale in (1, 1e-30, 1e30):
            vector = [pick.gauss(0, scale) for _ in range(size)]
            result = normalize(vector)
            assert close(exact(vector), result) and close(baseline.normalize(vector), result)
            assert math.isclose(math.hypot(*result), 1, rel_tol=1e-14)


@pytest.mark.parametrize(
    "vector",
    [[HUGE] * 9, [HUGE, 1.0], [-1e200, 1e-200], [TINY, TINY], [TINY], [3 * TINY, -4 * TINY],
     [2e-308, 1e-310, 0.0], [1e-200] * 50, [HUGE, TINY]],
)  # fmt: skip
def test_extreme_vectors(vector):
    result = normalize(vector)
    assert close(exact(vector), result)
    assert math.isclose(math.hypot(*result), 1, rel_tol=1e-14)


def test_zeros():
    assert normalize([0.0, -0.0, 0]) == [0.0, 0.0, 0.0]
    assert [math.copysign(1, value) for value in normalize([0.0, -0.0])] == [1, -1]
    assert all(type(value) is float for value in normalize([0, 0]))
    assert normalize([]) == [] and normalize_batch([]) == [] and normalize_batch([[]]) == [[]]
    for vector in ([0.0], [], [0, -0.0]):
        with pytest.raises(ValueError, match="no direction"):
            normalize(vector, zero="error")
    with pytest.raises(ValueError, match="zero must be"):
        normalize([1.0], zero="skip")
    with pytest.raises(ValueError, match="zero must be"):
        normalize_batch([], zero=None)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, 10**400])
@pytest.mark.parametrize("others", [[], [1.0], [math.inf], [0.0, HUGE]])
def test_values_that_are_not_finite(bad, others):
    for vector in ([bad, *others], [*others, bad]):
        with pytest.raises(ValueError):
            normalize(vector)
        with pytest.raises(ValueError, match="vector 1: "):
            normalize_batch([[1.0] * len(vector), vector])


def test_other_sequences_and_integers():
    assert normalize((3, 4)) == [0.6, 0.8]
    assert normalize_batch(iter([(3, 4), [0, 2]])) == [[0.6, 0.8], [0.0, 1.0]]
    for wrong in (["1", 2.0], [None], [1j]):
        with pytest.raises(TypeError):
            normalize(wrong)


def test_different_lengths():
    batch = [[1.0], [1.0], [3.0, 4.0]]
    with pytest.raises(ValueError, match="vector 2: 2 components, expected 1"):
        normalize_batch(batch)
    assert normalize_batch(batch, same_length=False) == [[1.0], [1.0], [0.6, 0.8]]


def test_the_input_is_not_changed_or_shared():
    batch = [[3.0, 4.0], [0.0, 0.0]]
    result = normalize_batch(batch)
    result[0][0] = result[1][0] = 9.0
    assert batch == [[3.0, 4.0], [0.0, 0.0]]
