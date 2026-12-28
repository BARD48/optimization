import math
import random
import struct
import sys
from array import array

import pytest

from velopt.native.buffer_input import baseline, optimized, sum_of_squares


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def numbers(count, seed=1):
    pick = random.Random(seed)
    return [pick.uniform(-1, 1) * 10 ** pick.randrange(-9, 9) for _ in range(count)]


def bits(number):
    return struct.pack("<d", number)


@pytest.mark.parametrize("count", [0, 1, 2, 7, 1000])
def test_every_kind_of_input_gives_the_same_bits(count):
    values = numbers(count)
    expected = bits(baseline.sum_of_squares(values))
    packed = array("d", values)
    raw = packed.tobytes()
    unaligned = memoryview(bytearray(b"\0" * 3 + raw))[3:].cast("d")
    gaps = array("d", (value for pair in zip(values, values, strict=True) for value in pair))
    for given in (
        values,
        tuple(values),
        iter(values),
        packed,
        memoryview(packed),
        memoryview(packed).toreadonly(),
        memoryview(raw).cast("d"),
        memoryview(bytearray(raw)).cast("d"),
        unaligned,
        memoryview(gaps)[::2],
    ):
        assert bits(sum_of_squares(given)) == expected, type(given)


def test_views_from_the_end():
    packed = array("d", numbers(9))
    backwards = baseline.sum_of_squares(packed.tolist()[::-1])
    assert bits(sum_of_squares(memoryview(packed)[::-1])) == bits(backwards)


def test_special_numbers():
    assert bits(sum_of_squares(array("d", [-0.0]))) == bits(0.0)
    assert sum_of_squares(array("d", [1e200])) == math.inf
    assert sum_of_squares(array("d", [-math.inf, 1])) == math.inf
    assert math.isnan(sum_of_squares(array("d", [math.nan, 1])))


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        (array("f", [1, 2]), "'f'"),
        (array("q", [1, 2]), "'q'"),
        (b"12345678", "'B'"),
        (bytearray(8), "'B'"),
        (memoryview(bytes(32)).cast("d", (2, 2)), "not 2 of 'd'"),
        (memoryview(bytes(8)).cast("d", ()), "not 0 of 'd'"),
    ],
)
def test_other_buffers_are_refused(values, reason):
    with pytest.raises(ValueError, match=reason):
        sum_of_squares(values)


def test_the_other_byte_order_is_never_taken_for_doubles():
    numpy = pytest.importorskip("numpy")
    swapped = numpy.array([1.0, 2.0], dtype=">f8" if sys.byteorder == "little" else "<f8")
    with pytest.raises(ValueError, match="doubles"):
        sum_of_squares(swapped)
    assert sum_of_squares(numpy.array([1.0, 2.0])) == 5.0


def test_what_is_not_a_number_is_refused():
    for wrong in (["1"], [None], 5, None):
        with pytest.raises(TypeError):
            sum_of_squares(wrong)


def test_the_buffer_is_free_again_after_success_and_after_an_error():
    for typecode in "df":
        packed = array(typecode, [1, 2, 3])
        try:
            assert sum_of_squares(packed) == 14.0
        except ValueError:
            assert typecode == "f"
        packed.append(4)  # raises BufferError while a view is held


def test_no_reference_is_kept():
    packed = array("d", numbers(10))
    before = sys.getrefcount(packed)
    for _ in range(50):
        sum_of_squares(packed)
    assert sys.getrefcount(packed) == before


def test_compiled_code_reads_in_place_or_declines(route):
    if route == "python":
        pytest.skip("about the extension")
    native = optimized._native.sum_of_squares
    packed = array("d", [1.0, 2.0, 3.0])
    assert native(packed) == native(memoryview(packed)) == 14.0
    raw = bytearray(1) + bytearray(packed.tobytes())
    for declined in (
        memoryview(packed)[::2],
        memoryview(raw)[1:].cast("d"),
        memoryview(bytes(32)).cast("d", (2, 2)),
        array("f", [1.0]),
        bytes(8),
        [1.0],
        None,
    ):
        assert native(declined) is None
    packed.append(4.0)
    assert optimized._native.sum_of_squares_of_objects([1, 2.0]) == 5.0
    assert optimized._native.sum_of_squares_of_objects(["1"]) is None
