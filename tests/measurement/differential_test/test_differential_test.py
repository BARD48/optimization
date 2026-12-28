import math
import random

import pytest

from velopt.measurement.differential_test import Outcome, baseline, compare_functions
from velopt.measurement.differential_test.benchmark import MISTAKES, numbers, reference


def lists(pick):
    return ([pick.randint(-50, 50) for _ in range(pick.randrange(30))],)


@pytest.mark.parametrize(
    ("mistaken", "smallest"),
    [
        (lambda n: sorted(set(n)), [0, 0]),
        (lambda n: sorted(n)[: len(n) - (len(n) >= 7)], [0] * 7),
        (lambda n: sorted(n) if len(n) < 3 else n, None),
        (lambda n: [0 if x == 17 else x for x in sorted(n)], [17]),
        (lambda n: sorted(n) if all(x > -20 for x in n) else [], [-20]),
        (lambda n: [min(n), *sorted(n)[1:]], []),
    ],
)
def test_the_smallest_input_with_the_mistake_is_found(mistaken, smallest):
    difference = compare_functions(sorted, mistaken, lists, runs=500)
    (found,) = difference.arguments
    if smallest is None:
        assert len(found) == 3 and max(map(abs, found)) <= 1
    else:
        assert found == smallest
    assert len(found) <= len(difference.first_found[0])
    assert difference.expected == Outcome(value=sorted(found))
    assert difference.expected != difference.actual


@pytest.mark.parametrize("name", MISTAKES)
def test_mistakes_that_pass_the_usual_examples_are_found(name):
    difference = compare_functions(reference, MISTAKES[name], numbers, runs=2000)
    assert difference is not None and str(difference).startswith("for ([")


def test_equal_functions_show_no_difference():
    seen = []

    def also_sorted(values):
        seen.append(len(values))
        return sorted(values, reverse=True)[::-1]

    assert compare_functions(sorted, also_sorted, lists, hard=[([],), ([1],)], runs=50) is None
    assert len(seen) == 52 and seen[:2] == [0, 1]


def test_exceptions_are_compared_by_type():
    def one(x):
        if x == 3:
            raise ValueError("one message")
        return x

    def same(x):
        if x == 3:
            raise ValueError("another message")
        return x

    def other(x):
        if x == 3:
            raise KeyError(x)
        return x

    def silent(x):
        return x

    inputs = [(n,) for n in range(6)]
    assert compare_functions(one, same, lists, hard=inputs, runs=0) is None
    difference = compare_functions(one, other, lists, hard=inputs, runs=0)
    assert difference.expected.error is ValueError and difference.actual.error is KeyError
    assert difference.arguments == (3,)
    assert str(difference) == (
        "for (3) the reference raises ValueError, the candidate raises KeyError"
    )
    assert compare_functions(one, silent, lists, hard=inputs, runs=0).actual == Outcome(value=3)


def test_a_function_that_changes_its_input_does_not_disturb_the_other():
    def in_place(values):
        values.sort()
        return values

    assert compare_functions(sorted, in_place, lists) is None
    given = [3, 1, 2]
    compare_functions(sorted, in_place, lists, hard=[(given,)], runs=0)
    assert given == [3, 1, 2]


def test_every_argument_is_made_smaller():
    def wrong(text, table, pair, share):
        return not (len(text) >= 2 and "k" in table and pair[1] > 4 and share > 0.5)

    def generate(pick):
        text = "".join(pick.choices("xyz", k=pick.randrange(9)))
        table = {key: pick.randrange(9) for key in pick.sample("ijklm", pick.randrange(1, 5))}
        return text, table, (pick.randrange(99), pick.randrange(99)), pick.uniform(0, 100)

    difference = compare_functions(lambda *a: True, wrong, generate, runs=1000)
    assert difference.arguments == ("aa", {"k": 0}, (0, 5), 1.0)


@pytest.mark.parametrize(
    ("value", "smallest"),
    [(b"abcdef", b"f"), ({1, 5, 9}, {5}), (True, True), (float("inf"), float("inf"))],
)
def test_other_types_shrink_as_far_as_they_can(value, smallest):
    def wrong(x):
        if isinstance(x, bytes):
            return b"f" not in x
        if isinstance(x, set):
            return 5 not in x
        return x is not True and x != math.inf

    difference = compare_functions(lambda x: True, wrong, lists, hard=[(value,)], runs=0)
    assert difference.arguments == (smallest,)


def test_unknown_types_stay_as_they_are():
    class Thing:
        pass

    difference = compare_functions(lambda x: 1, lambda x: 2, lists, hard=[(Thing(),)], runs=0)
    assert isinstance(difference.arguments[0], Thing) and difference.shrinks_tried == 0


def test_the_seed_repeats_the_search():
    def wrong(values):
        return sorted(values) if sum(values) % 11 else []

    one, two = (compare_functions(sorted, wrong, lists, seed=4) for _ in range(2))
    assert one == two
    assert compare_functions(sorted, wrong, lists, seed=5).first_found != one.first_found


def test_the_attempts_to_shrink_are_limited():
    calls = []

    def wrong(values):
        calls.append(1)
        return []

    def generate(pick: random.Random):
        return ([pick.randrange(10**9) for _ in range(500)],)

    difference = compare_functions(sorted, wrong, generate, max_shrinks=20)
    assert difference.shrinks_tried <= 20 and len(calls) <= 21
    untouched = compare_functions(sorted, wrong, generate, max_shrinks=0)
    assert untouched.arguments == untouched.first_found and untouched.shrinks_tried == 0


def test_equality_can_be_given():
    def nearly(x):
        return x * (1 + 1e-12)

    def floats(pick):
        return (pick.uniform(1, 2),)

    assert compare_functions(float, nearly, floats) is not None
    assert compare_functions(float, nearly, floats, equal=math.isclose) is None


def test_an_exit_is_not_swallowed():
    def leave(values):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        compare_functions(sorted, leave, lists)


def test_wrong_arguments_are_refused():
    with pytest.raises(TypeError, match="tuple"):
        compare_functions(sorted, sorted, lambda pick: [1, 2])
    with pytest.raises(ValueError):
        compare_functions(sorted, sorted, lists, runs=-1)


def test_the_examples_accept_a_wrong_function():
    assert baseline.same_on_examples(sorted, lambda n: sorted(set(n)), [([2, 1],), ([3],)])
    assert not baseline.same_on_examples(sorted, lambda n: n, [([2, 1],)])
