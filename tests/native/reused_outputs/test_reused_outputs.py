import ctypes
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.native.reused_outputs import CallFailed, baseline, read_each
from velopt.native.reused_outputs.example import c_frexp

INT, DOUBLE = ctypes.c_int, ctypes.c_double
PROTOTYPE = ctypes.CFUNCTYPE(INT, INT, ctypes.POINTER(INT), ctypes.POINTER(DOUBLE))


def library(*, fail_at=None, seen=None):
    """A C function written in Python: every fifth item writes nothing and still succeeds."""

    def body(item, number, half):
        if seen is not None:
            seen.append(item)
        number[0] = 999  # also a failing call leaves something behind
        if item == fail_at:
            return 0
        if item % 5 == 4:
            number[0] = 0
            return 1
        number[0], half[0] = item * 3, item / 2
        return 1

    return PROTOTYPE(body)


def expected(item):
    return (0, 0.0) if item % 5 == 4 else (item * 3, item / 2)


def test_rows_equal_those_of_new_holders_and_unwritten_outputs_stay_empty():
    function = library()
    items = random.Random(2).choices(range(-50, 50), k=400)
    rows = read_each(function, iter(items), [INT, DOUBLE])
    assert rows == baseline.read_each(function, items, [INT, DOUBLE])
    assert rows == [expected(item) for item in items]


def test_c_library_results_are_the_same_for_random_numbers():
    frexp = c_frexp()
    draw = random.Random(5)
    numbers = [draw.uniform(-1, 1) * 10.0 ** draw.randrange(-300, 300) for _ in range(500)]
    numbers += [0.0, -0.0, 1.0, float("inf"), 5e-324]
    rows = read_each(frexp, numbers, [INT], succeeded=None)
    usual = baseline.read_each(frexp, numbers, [INT], succeeded=None)
    assert repr(rows) == repr(usual)
    assert all(type(mantissa) is float and type(power) is int for mantissa, power in rows)


@pytest.mark.parametrize("fail_at", [0, 7, 19])
def test_a_failure_stops_at_the_same_item_as_the_plain_route(fail_at):
    outcomes = []
    for read in (baseline.read_each, read_each):
        seen = []
        with pytest.raises(CallFailed) as caught:
            read(library(fail_at=fail_at, seen=seen), range(20), [INT, DOUBLE])
        error = caught.value
        outcomes.append((error.position, error.item, error.returned, seen))
    assert outcomes[0] == outcomes[1] == (fail_at, fail_at, 0, list(range(fail_at + 1)))
    assert str(fail_at) in str(error)


def test_the_judge_of_the_status_is_free():
    function = library()
    with pytest.raises(CallFailed):
        read_each(function, [1], [INT, DOUBLE], succeeded=lambda code: code == 0)
    assert read_each(function, [2], [INT, DOUBLE], succeeded=None) == [(1, 6, 1.0)]


@pytest.mark.parametrize(("read", "made"), [(read_each, 1), (baseline.read_each, 100)])
def test_holders_are_made_once(read, made):
    count = []

    class Counted(INT):
        def __init__(self, *value):
            count.append(1)
            INT.__init__(self, *value)  # super() fails here on some versions

    rows = read(library(), range(100), [Counted, DOUBLE])
    assert len(count) == made
    assert rows == [expected(item) for item in range(100)]
    assert {type(value) for row in rows for value in row} == {int, float}


def test_text_is_copied_before_the_next_call():
    shared = ctypes.create_string_buffer(16)
    prototype = ctypes.CFUNCTYPE(INT, INT, ctypes.POINTER(ctypes.c_char_p))

    def body(item, out):
        shared.value = b"item %d" % item  # the library overwrites its own buffer each time
        out[0] = ctypes.cast(shared, ctypes.c_char_p)
        return 1

    rows = read_each(prototype(body), range(3), [ctypes.c_char_p])
    assert rows == [(b"item 0",), (b"item 1",), (b"item 2",)]


def test_special_items_take_the_other_route():
    seen, other = [], []

    def plain(item):
        other.append(item)
        return ("special", item)

    for read in (baseline.read_each, read_each):
        rows = read(
            library(seen=seen), range(8), [INT, DOUBLE], special=lambda n: n % 3 == 0, plain=plain
        )
        assert rows == [("special", n) if n % 3 == 0 else expected(n) for n in range(8)]
    assert seen == [1, 2, 4, 5, 7] * 2 and other == [0, 3, 6] * 2


def test_threads_never_share_holders():
    start = threading.Barrier(4)

    def body(item, number, half):
        number[0] = item
        time.sleep(0)  # let another thread write between these two
        half[0] = item / 2
        return 1

    function = PROTOTYPE(body)

    def work(first):
        start.wait(10)
        items = range(first, first + 200)
        return read_each(function, items, [INT, DOUBLE]) == [(n, n / 2) for n in items]

    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(work, [0, 1000, 2000, 3000])) == [True] * 4


def test_nothing_to_read_and_refused_arguments():
    function = library()
    assert read_each(function, [], [INT, DOUBLE]) == []

    class Pair(ctypes.Structure):
        _fields_ = [("a", INT)]

    for outputs in ([], [Pair], [INT * 3]):
        with pytest.raises(TypeError, match="simple ctypes"):
            read_each(function, [1], outputs)
    with pytest.raises(ValueError, match="together"):
        read_each(function, [1], [INT, DOUBLE], special=bool)
    with pytest.raises(ctypes.ArgumentError):
        read_each(function, ["one"], [INT, DOUBLE])


def test_character_boxes_equal_those_of_the_wrapper():
    pdfium = pytest.importorskip("pypdfium2")
    import pypdfium2.raw as raw

    from velopt.bench.pdfs import Page, make_pdf

    pdf = make_pdf([Page(lines=["Çok güzel, 50 € (x)", "two words-", "joined"]), "text"])
    with pdfium.PdfDocument(pdf) as document:
        for page in document:
            textpage = page.get_textpage()
            count = textpage.count_chars()
            options = {"fixed": (textpage,)}
            rows = read_each(raw.FPDFText_GetCharBox, range(count), [DOUBLE] * 4, **options)
            usual = baseline.read_each(
                raw.FPDFText_GetCharBox, range(count), [DOUBLE] * 4, **options
            )
            assert rows == usual and count > 20
            assert [(left, bottom, right, top) for left, right, bottom, top in rows] == [
                textpage.get_charbox(index) for index in range(count)
            ]
            with pytest.raises(CallFailed) as caught:
                read_each(
                    raw.FPDFText_GetCharBox, [0, count + 5, 1], [DOUBLE] * 4, fixed=(textpage,)
                )
            assert caught.value.position == 1
            textpage.close()
            page.close()
