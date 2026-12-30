import json
import math
import random
import threading

import pytest

from velopt.native.digit_runs import NumberListError, baseline, count_numbers, optimized


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif not hasattr(optimized._native, "count_numbers"):
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def reference(entry):
    """What JSON calls a number, asked from Python's own parser."""
    if entry != entry.strip() or not entry or entry[-1:] in b"yN" or entry[:1] in b'"[{tfn':
        return False
    try:
        return isinstance(json.loads(entry), (int, float))
    except ValueError:
        return False


def outcome(data, separator=b","):
    try:
        return count_numbers(data, separator)
    except NumberListError as error:
        return -1 - error.position


def expected(data, separator=b","):
    start = count = 0
    for entry in data.split(separator) if data else []:
        if not reference(entry):
            return -1 - start
        start += len(entry) + 1
        count += 1
    return count


def test_lists():
    assert count_numbers(b"") == 0
    assert count_numbers(b"0") == 1
    assert count_numbers(b"0.25,-3,1e-7,1E+5,-0.0") == 5
    assert count_numbers(b"1\t22\t333", b"\t") == 3
    assert count_numbers(b"1" * 5000 + b"," + b"0." + b"9" * 5000) == 2


@pytest.mark.parametrize(
    ("data", "position"),
    [
        (b",", 0),
        (b"1,", 2),
        (b"1,,2", 2),
        (b"1, 2", 2),
        (b"1,2 ", 2),
        (b"10,01", 3),
        (b"10,-", 3),
        (b"10,.5", 3),
        (b"10,5.", 3),
        (b"10,5.e3", 3),
        (b"10,5e", 3),
        (b"10,5e+", 3),
        (b"10,+5", 3),
        (b"12345678x,1", 0),
        (b"1,2,NaN", 4),
        (b"1,2\n", 2),
        ("1,\u0661".encode(), 2),
    ],
)
def test_the_first_wrong_entry_is_named(data, position):
    with pytest.raises(NumberListError, match=f"at byte {position} is not a number") as caught:
        count_numbers(data)
    assert caught.value.position == position
    with pytest.raises(ValueError, match="is not a number"):
        baseline.count_numbers(data)


def test_a_long_wrong_entry_is_shown_shortened():
    with pytest.raises(NumberListError) as caught:
        count_numbers(b"1," + b"7" * 100_000 + b"x")
    assert len(str(caught.value)) < 120


def test_every_byte_at_every_place_of_a_long_number():
    for byte in range(256):
        for place in range(26):
            data = bytearray(b"5" * 26 + b",7")
            data[place] = byte
            assert outcome(bytes(data)) == expected(bytes(data)), (byte, place)


def test_random_lists_and_random_damage():
    pick = random.Random(3)
    wrong = 0
    for _ in range(1500):
        entries = []
        for _ in range(pick.randrange(1, 6)):
            value = pick.choice(
                [
                    pick.random(),
                    -pick.random() * 10.0 ** pick.randrange(-20, 20),
                    pick.randrange(10 ** pick.randrange(1, 25)),
                ]
            )
            entries.append(repr(value))
        data = bytearray(",".join(entries).encode())
        assert count_numbers(bytes(data)) == len(entries) == baseline.count_numbers(bytes(data))
        data[pick.randrange(len(data))] = pick.choice(b"0189+-.eE, x\0\xff")
        assert outcome(bytes(data)) == expected(bytes(data)), bytes(data)
        wrong += outcome(bytes(data)) < 0
    assert 300 < wrong < 1400


def test_what_is_accepted_can_be_read():
    data = b"0.1,-2.5e-3,12345678901234567890"
    values = json.loads(b"[" + data + b"]")
    assert len(values) == count_numbers(data)
    assert all(math.isfinite(value) for value in values)


@pytest.mark.parametrize("separator", [b"", b"ab", b"0", b"9", b"+", b"-", b".", b"e", b"E"])
def test_separators_that_would_be_ambiguous(separator):
    with pytest.raises(ValueError, match="not a separator"):
        count_numbers(b"1", separator)


def test_only_bytes():
    for data in ("1,2", bytearray(b"1,2"), None):
        with pytest.raises(TypeError, match="expected bytes"):
            count_numbers(data)


def test_threads_work_side_by_side():
    data = b",".join(b"%d" % n for n in range(20_000))
    results = []

    def work():
        results.extend(count_numbers(data) for _ in range(5))

    threads = [threading.Thread(target=work, daemon=True) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == [20_000] * 20


def test_all_ways_of_the_extension_agree(route):
    if route == "python":
        pytest.skip("about the extension")
    native = optimized._native.count_numbers
    long = [b"7" * length + end for length in range(1, 40) for end in (b"", b",1", b"x", b".5,2")]
    for data in (b"", b"1,", b"-,1", b"0.5,1e5", b"0." + b"3" * 17 + b",-1", *long):
        ways = {native(data, ord(","), way) for way in ("mixed", "words", "bytes")}
        assert len(ways) == 1
    assert native(b"1,2", ord("."), "mixed") is None
    assert native(b"1,2", ord(","), "no such way") is None
