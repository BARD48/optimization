import random

import pytest

from velopt.reliability.size_prediction import (
    ExpressionError,
    TooLarge,
    bounded_eval,
    bounded_power,
)
from velopt.reliability.size_prediction.baseline import eval_then_check


class Counted(int):
    """An integer that counts how often it is really raised to a power."""

    powers = 0

    def __pow__(self, other, modulo=None):
        Counted.powers += 1
        return int(self) ** other


def outcome(function, *arguments, **options):
    try:
        value = function(*arguments, **options)
    except Exception as error:
        return type(error)
    return type(value), value


@pytest.mark.parametrize("base", [2, 3, 4, 7, 8, 255, 256, 257, -2, -3, -8, 10**20])
def test_a_power_is_refused_exactly_above_the_limit(base):
    for exponent in range(1, 140):
        true = base**exponent
        if true.bit_length() <= 256:
            assert bounded_power(base, exponent, max_bits=256) == true
        else:
            with pytest.raises(TooLarge):
                bounded_power(base, exponent, max_bits=256)


def test_a_huge_power_is_refused_without_computing_it():
    Counted.powers = 0
    with pytest.raises(TooLarge):
        bounded_power(Counted(9), 10**30)
    assert Counted.powers == 0
    assert bounded_power(Counted(9), 3) == 729 and Counted.powers == 1


@pytest.mark.parametrize("base", [0, 1, -1])
@pytest.mark.parametrize("exponent", [0, 1, 2, 10**30, 10**30 + 1])
def test_bases_that_never_grow_take_any_exponent(base, exponent):
    assert bounded_power(base, exponent, max_bits=8) == base**exponent


def test_negative_exponents_are_as_in_python():
    assert bounded_power(2, -2) == 0.25
    with pytest.raises(ZeroDivisionError):
        bounded_power(0, -1)


def random_expression(pick, depth):
    if depth == 0 or pick.random() < 0.2:
        number = pick.choice(["2.5", "0.1", "1e3"]) if pick.random() < 0.05 else None
        return number or str(pick.randint(0, pick.choice([4, 40])))
    if pick.random() < 0.15:
        return pick.choice("+-~") + random_expression(pick, depth - 1)
    left, right = (random_expression(pick, depth - 1) for _ in range(2))
    sign = pick.choice(["+", "-", "*", "/", "//", "%", "&", "|", "^", "<<", ">>", "**"])
    text = f"{left} {sign} {right}"
    return f"({text})" if pick.random() < 0.7 else text


def test_the_value_or_error_is_pythons_for_random_expressions():
    pick, allowed, refused = random.Random(1), 0, 0
    for _ in range(1500):
        # Python is asked only for what was allowed, so it never gets a huge one.
        expression = random_expression(pick, 3)
        ours = outcome(bounded_eval, expression, max_bits=32)
        if ours is TooLarge:
            refused += 1
            continue
        if ours is ExpressionError:
            python = outcome(eval, expression)  # complex, or an error with a complex operand
            assert isinstance(python, type) or python[0] is complex, expression
            continue
        assert ours == outcome(eval, expression), expression
        allowed += 1
    assert allowed > 800 and refused > 50


@pytest.mark.parametrize(
    "expression",
    [
        "9**9**9",
        "9**9**9**9",
        "((10**300)**30)**30",
        "-9**9**9",
        "1 << 10**12",
        "1 << (1 << 40)",
        "'ab' * 10**15",
        "10**15 * 'ab'",
        "('a' * 9999) + 'bc'",
        "(" + "*".join(["999999999999"] * 70) + ")**9",
        "(" + "*".join(str(n) for n in range(100, 300)) + ")**50",
        "2**9999 * 2**9999",
        "2**9999 + 2**9999 + 2**9999",
        "0x" + "f" * 900 + "**4",
        "1" * 1001,
    ],
)
def test_what_would_be_too_large_is_refused(expression):
    with pytest.raises(TooLarge):
        bounded_eval(expression)


def test_a_long_product_stops_at_the_first_step_above_the_limit():
    factorial = " * ".join(str(n) for n in range(1, 60))
    assert bounded_eval(factorial, max_bits=300) == eval(factorial)
    with pytest.raises(TooLarge):
        bounded_eval(factorial, max_bits=200)


def test_limits_are_exact_for_text_shifts_and_literals():
    assert bounded_eval("'ab' * 5", max_text=10) == "ababababab"
    assert bounded_eval("'ab' * -5") == "" == bounded_eval("0 * 'ab'")
    with pytest.raises(TooLarge):
        bounded_eval("'ab' * 5 + 'c'", max_text=10)
    with pytest.raises(TooLarge):
        bounded_eval("'abcdefghijk'", max_text=10)
    assert bounded_eval("1 << 7", max_bits=8) == 128
    with pytest.raises(TooLarge):
        bounded_eval("1 << 8", max_bits=8)
    with pytest.raises(TooLarge):
        bounded_eval("256", max_bits=8)
    assert bounded_eval("0 << 10**30") == 0 == bounded_eval("5 >> 10**30")


@pytest.mark.parametrize(
    "expression",
    [
        "",
        "   ",
        "1 +",
        "1; 2",
        "x",
        "print(1)",
        "__import__('os')",
        "().__class__",
        "'a'.join",
        "'abc'[0]",
        "[1] * 3",
        "(1, 2)",
        "{1: 2}",
        "lambda: 1",
        "1 if 2 else 3",
        "1 < 2",
        "1 and 2",
        "not 1",
        "f'{1:>9999}'",
        "'%9999d' % 1",
        "'a' - 'b'",
        "'a' * 1.0",
        "True + 1",
        "None",
        "...",
        "b'a' * 3",
        "2j",
        "(-8) ** 0.5",
        "(y := 5)",
        "2 @ 3",
        "1\x00",
        "(" * 400 + "1" + ")" * 400,
    ],
)
def test_everything_but_arithmetic_is_refused(expression):
    with pytest.raises(ExpressionError) as caught:
        bounded_eval(expression)
    assert caught.type is ExpressionError


@pytest.mark.parametrize("sign", ["-", "+", "~"])
def test_deep_nesting_ends_in_a_value_or_a_refusal(sign):
    assert outcome(bounded_eval, sign * 900 + "1") in ((int, 1), ExpressionError)
    long = "1" + "+1" * 499
    assert bounded_eval(long) == 500


def test_the_errors_of_the_arithmetic_are_pythons():
    for expression in ("1 / 0", "1.5 << 2", "1 << -1", "10.0 ** 999", "2**9999 / 3", "-'a'"):
        assert outcome(bounded_eval, expression) is outcome(eval, expression), expression
    # Left before right: the division fails before anybody looks at the power.
    with pytest.raises(ZeroDivisionError):
        bounded_eval("1 / 0 + 9**9**9")


def test_the_baseline_gives_the_same_where_it_can():
    for expression in ("2 + 3 * 4", "'ab' * 3", "7 / 2", "2**100"):
        assert eval_then_check(expression) == bounded_eval(expression)
    with pytest.raises(TooLarge):
        eval_then_check("2**20000")
    with pytest.raises(TooLarge):
        eval_then_check("'a' * 20000")
