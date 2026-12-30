import math
import random
import struct
from array import array

import pytest

from velopt.native.coarse_call import baseline, dot_each, dot_many, optimized


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def rows_and_query(rows, width, seed=1):
    pick = random.Random(seed)
    numbers = array(
        "d", (pick.uniform(-1, 1) * 10 ** pick.randrange(-9, 9) for _ in range(rows * width))
    )
    return numbers, array("d", (pick.uniform(-1, 1) for _ in range(width)))


def bits(numbers):
    return [struct.pack("<d", number) for number in numbers]


@pytest.mark.parametrize(("rows", "width"), [(1, 1), (3, 1), (1, 9), (40, 7), (17, 64)])
def test_every_bit_is_that_of_a_plain_loop(rows, width):
    matrix, query = rows_and_query(rows, width)
    expected = baseline.dot_many(memoryview(matrix), memoryview(query))
    assert len(expected) == rows
    assert bits(dot_many(matrix, query)) == bits(expected)
    assert bits(dot_many(matrix.tolist(), query.tolist())) == bits(expected)
    pieces = [matrix[at : at + width] for at in range(0, len(matrix), width)]
    for batch in (1, 2, rows, 1000):
        assert bits(dot_each(iter(pieces), query, batch=batch)) == bits(expected)


def test_a_sum_that_other_ways_of_adding_would_round_differently():
    matrix = array("d", [1e16, 1.0, -1e16, 0.1])
    ones = array("d", [1.0] * 4)
    assert dot_many(matrix, ones) == [0.1]  # an exact sum would give 1.1


def test_special_numbers():
    inf, nan = math.inf, math.nan
    answers = dot_many([inf, 1, inf, -1, nan, 0, 1e308, 1e308, -0.0, -0.0], [1, 10])
    assert answers[:2] == [inf, inf] and math.isnan(answers[2]) and answers[3] == inf
    assert bits(answers[4:]) == bits([0.0])


def test_no_rows():
    assert dot_many(array("d"), array("d", [1])) == []
    assert dot_many([], [1.0]) == []
    assert list(dot_each([], [1.0])) == []


def test_other_views_of_doubles_are_read_as_well():
    matrix = array("d", range(12))
    packed = memoryview(matrix.tobytes()).cast("d")
    query = memoryview(struct.pack("2d", 1, 10)).cast("d")
    expected = dot_many(matrix, [1, 10])
    assert dot_many(packed, query) == expected
    assert dot_many(memoryview(matrix)[::2], query) == dot_many(matrix[::2], [1, 10])
    shifted = memoryview(bytearray(b"\0" + matrix.tobytes()))[1:].cast("d")
    assert dot_many(shifted, query) == expected


@pytest.mark.parametrize(
    ("matrix", "query", "reason"),
    [
        ([1, 2, 3], [1, 2], "3 numbers are not rows of 2"),
        ([1, 2], [], "rows of 0"),
        ([], [], "rows of 0"),
        (array("f", [1, 2]), [1, 2], "'f'"),
        (b"12345678", [1], "'B'"),
        (memoryview(bytes(32)).cast("d", (2, 2)), [1, 2], "one dimension"),
    ],
)
def test_wrong_shapes_and_formats_are_refused(matrix, query, reason):
    with pytest.raises(ValueError, match=reason):
        dot_many(matrix, query)


def test_what_is_not_a_number_is_refused():
    for wrong in (["1"], [None], [[1.0]]):
        with pytest.raises(TypeError):
            dot_many(wrong, [1.0])


def test_a_wrong_row_is_reported_after_the_answers_before_it():
    answers = dot_each([[1.0], [2.0], [3.0, 4.0], [5.0]], [10.0])
    assert [next(answers), next(answers)] == [10.0, 20.0]
    with pytest.raises(ValueError, match="row 2 has 2 numbers"):
        next(answers)
    with pytest.raises(ValueError, match="batch"):
        dot_each([], [1.0], batch=0)
    with pytest.raises(ValueError, match="empty"):
        dot_each([], [])


def test_rows_are_taken_only_as_far_as_the_batch_needs():
    taken = []

    def rows():
        for number in range(10):
            taken.append(number)
            yield [float(number)]

    answers = dot_each(rows(), [1.0], batch=4)
    assert taken == []
    assert next(answers) == 0.0
    assert taken == [0, 1, 2, 3]


def test_the_border_is_crossed_once_for_a_batch(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    calls = []

    class Counting:
        @staticmethod
        def dot_many(rows, query):
            calls.append(len(rows))
            return original(rows, query)

    original = optimized._native.dot_many
    monkeypatch.setattr(optimized, "_native", Counting)
    matrix, query = rows_and_query(1000, 4)
    dot_many(matrix, query)
    assert calls == [4000]
    calls.clear()
    pieces = [matrix[at : at + 4] for at in range(0, 4000, 4)]
    list(dot_each(pieces, query, batch=300))
    assert calls == [1200, 1200, 1200, 400]


def test_buffers_are_free_again_afterwards():
    matrix, query = rows_and_query(5, 3)
    dot_many(matrix, query)
    with pytest.raises(ValueError):
        dot_many(matrix, query[:2])
    matrix.append(1.0)  # raises BufferError while a view is held
    query.append(1.0)
