import json
import random

import pytest

from velopt.bench.data import vectors
from velopt.vectors.pass_stored_text import baseline, copy_vector_text


def accepted(text):
    try:
        return copy_vector_text(text) is text
    except ValueError:
        return False


def test_a_vector_comes_back_as_the_same_text():
    for vector in vectors(20, 50):
        text = "[" + ",".join(map(repr, vector)) + "]"
        assert copy_vector_text(text) is text
        assert copy_vector_text(text, dims=50) == baseline.copy_vector_text(text)
    text = "[0.10,1E+05,-0,0e0,1e999,123456789012345678901234567890]"
    assert copy_vector_text(text) is text


@pytest.mark.parametrize(
    "text",
    ["", "[]", "[", "]", "1.0", "[1.0", "1.0]", "[1.0,]", "[,1.0]", "[1.0,,1.0]", "[1.0 ,2.0]",
     " [1.0]", "[1.0]\n", "[1.0]x", "[01]", "[-01]", "[1.]", "[.5]", "[+1]", "[1e]", "[1e+]",
     "[1.e5]", "[--1]", "[-]", "[NaN]", "[inf]", "[Infinity]", "[null]", "[true]", '["1"]',
     "[[1]]", "[1_0]", "[0x1]", "[١]", "[1;2]", "{1}", "[1.0]; DROP TABLE x", "[1.0][2.0]",
     "[1.0,2.0]\x00"],
)  # fmt: skip
def test_other_texts_are_refused(text):
    with pytest.raises(ValueError, match="not a vector"):
        copy_vector_text(text)


def test_the_verdict_on_random_texts_is_that_of_a_json_parser():
    pick = random.Random(1)
    good = 0
    for _ in range(20_000):
        text = "[" + "".join(pick.choices("01-+.eE,", k=pick.randrange(1, 8))) + "]"
        try:
            expected = bool(json.loads(text))
        except ValueError:
            expected = False
        assert accepted(text) == expected, text
        good += expected
    assert good > 200


def test_the_number_of_components():
    text = "[1.0,2.0,3.0]"
    assert copy_vector_text(text, dims=3) is text
    for dims in (0, 1, 2, 4, -1):
        with pytest.raises(ValueError, match=f"expected {dims} components, got 3"):
            copy_vector_text(text, dims=dims)


@pytest.mark.parametrize(
    "text",
    ["[" + "1" * 200_000 + "x", "[" + "1," * 100_000, "[" + "1.5e5," * 50_000 + "x]",
     "[1." + "0" * 200_000, "[" + "-" * 200_000, "[" + "1e" * 100_000],
    ids=["digits", "commas", "numbers", "decimals", "signs", "exponents"],
)  # fmt: skip
def test_long_texts_fail_in_one_pass(text):
    # With ordinary repeats some of these would be tried in a quadratic number of ways and hang.
    with pytest.raises(ValueError):
        copy_vector_text(text)


def test_other_types():
    for wrong in (b"[1.0]", None, [1.0]):
        with pytest.raises(TypeError):
            copy_vector_text(wrong)
