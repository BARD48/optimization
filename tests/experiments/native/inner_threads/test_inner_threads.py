import random
import struct
from array import array
from concurrent.futures import ThreadPoolExecutor

import pytest

from experiments.native.inner_threads import baseline, dot_many_threads, optimized


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
        monkeypatch.setattr(baseline, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def views(rows, width, seed=1):
    pick = random.Random(seed)
    numbers = [pick.uniform(-1, 1) * 10 ** pick.randrange(-9, 9) for _ in range((rows + 1) * width)]
    packed = memoryview(struct.pack(f"{len(numbers)}d", *numbers)).cast("d")
    return packed[width:], packed[:width]


def bits(numbers):
    return struct.pack(f"{len(numbers)}d", *numbers)


@pytest.mark.parametrize(("rows", "width"), [(1, 1), (1, 40), (2, 3), (37, 11), (200, 8)])
def test_the_number_of_threads_changes_no_bit(rows, width):
    matrix, query = views(rows, width)
    expected = [
        optimized._in_python(matrix[at : at + width], query)[0]
        for at in range(0, rows * width, width)
    ]
    for threads in (1, 2, 3, 7, 64):
        assert bits(dot_many_threads(matrix, query, threads=threads)) == bits(expected)
        assert bits(baseline.dot_many(matrix, query, threads=threads)) == bits(expected)


def test_writable_buffers_and_no_rows():
    assert dot_many_threads(array("d", [1, 2, 3, 4]), array("d", [1, 10]), threads=2) == [21, 43]
    assert dot_many_threads(array("d"), array("d", [1]), threads=4) == []


def test_callers_at_the_same_time():
    cases = [views(50 + n, 16, seed=n) for n in range(6)]
    expected = [dot_many_threads(*case) for case in cases]
    with ThreadPoolExecutor(6) as pool:
        futures = [pool.submit(dot_many_threads, *case, threads=3) for case in cases * 5]
        assert [future.result(timeout=20) for future in futures] == expected * 5


@pytest.mark.parametrize("threads", [0, -1, 65, 2.0, True, None])
def test_the_number_of_threads_is_bounded(threads):
    with pytest.raises(ValueError, match="threads"):
        dot_many_threads(array("d", [1]), array("d", [1]), threads=threads)


@pytest.mark.parametrize(
    ("matrix", "query"),
    [
        (array("d", [1, 2, 3]), array("d", [1, 2])),
        (array("d"), array("d")),
        (array("f", [1]), array("d", [1])),
        (array("d", [1]), b"12345678"),
        (memoryview(bytes(32)).cast("d", (2, 2)), array("d", [1, 2])),
    ],
)
def test_wrong_shapes_and_formats_are_refused(matrix, query):
    with pytest.raises(ValueError):
        dot_many_threads(matrix, query, threads=2)
