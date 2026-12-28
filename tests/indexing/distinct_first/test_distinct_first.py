import random

import pytest

from velopt.indexing.distinct_first import baseline, transform_counts


@pytest.mark.parametrize("transform", [str.lower, len, lambda word: word[:1], lambda word: None])
def test_counts_and_order_are_those_of_the_plain_loop(transform):
    pick = random.Random(13)
    for _ in range(100):
        values = [
            "".join(pick.choices("aAbB", k=pick.randrange(4))) for _ in range(pick.randrange(60))
        ]
        expected = baseline.transform_counts(values, transform)
        result = transform_counts(iter(values), transform)
        assert list(result.items()) == list(expected.items())


def test_each_different_value_is_transformed_once_in_order_of_appearance():
    calls = []
    counts = transform_counts("abacabad", lambda letter: calls.append(letter) or letter in "ab")
    assert calls == ["a", "b", "c", "d"]
    assert counts == {True: 6, False: 2}


def test_none_and_empty_input():
    assert transform_counts([], str.lower) == {}
    assert transform_counts([None, None, 0], lambda value: value is None) == {True: 2, False: 1}


def test_equal_values_count_as_one():
    assert transform_counts([1, 1.0, True], str) == {"1": 3}


def test_errors_are_passed_on():
    with pytest.raises(ValueError, match="invalid literal"):
        transform_counts(["1", "x", "2"], int)
    with pytest.raises(TypeError, match="unhashable"):
        transform_counts([["a"]], len)
    with pytest.raises(TypeError, match="unhashable"):
        transform_counts(["a"], list)
