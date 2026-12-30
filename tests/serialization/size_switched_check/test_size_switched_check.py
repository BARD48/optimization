import io
import json
import random

import pytest

from velopt.serialization.size_switched_check import LinesVerdict, check_lines
from velopt.serialization.size_switched_check.benchmark import SUITE


def verdict(data, **settings):
    """The verdict of both ways, which has to be the same on each side of the switch."""
    whole, stream, *border = (
        check_lines(io.BytesIO(data), whole_below=below, **settings)
        for below in (len(data) + 1, 0, len(data) - 1 if data else 0, len(data))
    )
    assert whole == stream and set(border) == {whole}
    return whole


GOOD = b'{"a": [1, 2]}'


@pytest.mark.parametrize(
    ("data", "lines"),
    [
        (b"", 0),
        (GOOD, 1),
        (GOOD + b"\n", 1),
        (GOOD + b"\n" + GOOD, 2),
        (b"1\r\n 2 \r\n", 2),  # a carriage return is white space
        ('"\u2028 \u0085 \x7f ç"\nnull\n'.encode(), 2),  # these do not end a line
        (b'"\\n"\n{"a":1,"a":2}\n-0.5e-3\n[]', 4),
    ],
)
def test_good_lines(data, lines):
    assert verdict(data) == LinesVerdict(lines)
    assert verdict(data).ok


@pytest.mark.parametrize(
    ("bad", "message", "column"),
    [
        (b"", "empty line", None),
        (b" \r", "empty line", None),
        (b"1, 2", "Extra data", 2),
        (b"1 2", "Extra data", 3),
        (b"[1", "Expecting ',' delimiter", 3),
        (b"2]", "Extra data", 2),
        (b"]", "Expecting value", 1),
        (b'{"a": }', "Expecting value", 7),
        (b'"open', "Unterminated string starting at", 1),
        (b'"tab\t"', "Invalid control character at", 5),
        ('"ğ" x'.encode(), "Extra data", 5),
        (b'"\xc3\xa7\xc3"', "not UTF-8", 3),
        (b"\xff", "not UTF-8", 1),
        ("\ufeff1".encode(), None, 1),  # a byte order mark: the message names it
        (b"[NaN]", "NaN is not JSON", None),
        (b"-Infinity", "-Infinity is not JSON", None),
        (b"'a'", "Expecting value", 1),
    ],
)
@pytest.mark.parametrize("before", [0, 3])
@pytest.mark.parametrize("after", [0, 2])
def test_the_first_bad_line_is_found_at_the_same_place(bad, message, column, before, after):
    data = b"\n".join([GOOD] * before + [bad] + [GOOD] * after) + b"\n"
    found = verdict(data)
    assert (found.ok, found.lines, found.line) == (False, before, before + 1)
    assert found.column == column
    assert found.error == message or message is None


def test_lines_that_are_only_valid_together_are_refused():
    for data in (
        b"[1\n2]",
        b'{"a": 1\n"b": 2}',
        b"1, 2\n3",
        b"[1\n2]\n3, 4, 5",
        b'"a\nb"',
        b"[\n]",
    ):
        assert verdict(data).line == 1
    # The right number of values, but in the wrong lines.
    assert verdict(b"[1\n2]\n3,4,5\n6").line == 1
    assert verdict(b"1,2\n\n3").line == 1


def test_an_input_that_guesses_the_marker(monkeypatch):
    data = b'[1\n2], "known", 3'
    assert verdict(data).line == 1
    # This is why the marker is random: an input that knows it could balance its lines.
    monkeypatch.setattr("secrets.token_hex", lambda size: "known")
    assert check_lines(io.BytesIO(data)).ok


def test_a_number_with_too_many_digits_and_deep_nesting():
    long_number = verdict(b"1\n" + b"9" * 5000)
    assert long_number.line == 2 and "digits" in long_number.error
    deep = verdict(b"1\n" + b"[" * 200_000 + b"\n1")
    assert (deep.line, deep.error) == (2, "nested too deeply")


def test_the_length_of_a_line_is_limited_in_both_ways():
    for ending in (b"", b"\n", b"\n1"):
        assert verdict(b"1\n" + b'"' + b"x" * 8 + b'"' + ending, max_line=10).ok
        found = verdict(b"1\n" + b'"' + b"x" * 9 + b'"' + ending, max_line=10)
        assert found == LinesVerdict(1, "more than 10 bytes", 2)


def test_random_files():
    pick = random.Random(14)
    pieces = [b"1", b"[", b"]", b",", b'"', b"\n", b"\n", b" ", b"{}", b"a", b"\\", b"\xc3\xa7"]
    accepted = 0
    for _ in range(3000):
        data = b"".join(pick.choices(pieces, k=pick.randint(0, 9)))
        found = verdict(data)
        accepted += found.ok
        rows = data.removesuffix(b"\n").split(b"\n") if data else []
        good = 0
        for row in rows:
            try:
                json.loads(row)
            except ValueError:
                break
            good += 1
        assert (found.ok, found.lines) == (good == len(rows), good)
    assert accepted > 200


def test_values_are_checked_once_and_in_order():
    def check(value):
        seen.append(value)
        return "seven" if value == 7 else None

    for below in (0, 100):
        seen = []
        found = check_lines(io.BytesIO(b"5\n6\n7\n8\n"), whole_below=below, check=check)
        assert found == LinesVerdict(2, "seven", 3) and seen == [5, 6, 7]
    seen = []
    assert verdict(b"7\nbroken", check=check).line == 1  # the earlier error counts, not the kind
    assert check_lines(io.BytesIO(b"1"), check=lambda value: "").ok is False


def test_an_error_in_the_check_is_passed_on():
    def check(value):
        raise ValueError("a bug")

    for below in (0, 100):
        with pytest.raises(ValueError, match="a bug"):
            check_lines(io.BytesIO(b"1"), whole_below=below, check=check)


def test_a_path_and_an_open_file(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_bytes(b"not JSON\n1\n2\n")
    assert check_lines(path) == check_lines(str(path)) == LinesVerdict(0, "Expecting value", 1, 1)
    with open(path, "rb") as file:
        file.readline()
        for below in (0, 100):
            file.seek(9)
            assert check_lines(file, whole_below=below) == LinesVerdict(2)
        assert not file.closed
    with pytest.raises(FileNotFoundError):
        check_lines(tmp_path / "missing")


def test_a_large_input_is_not_read_as_a_whole():
    class Watched(io.BytesIO):
        largest = 0

        def read(self, size=-1):
            got = super().read(size)
            self.largest = max(self.largest, len(got))
            return got

        def readline(self, size=-1):
            got = super().readline(size)
            self.largest = max(self.largest, len(got))
            return got

    file = Watched(b'"0123456789"\n' * 10_000)
    assert check_lines(file, whole_below=1000) == LinesVerdict(10_000)
    assert file.largest == 13
    endless = Watched(b'"' + b"x" * 100_000)
    assert check_lines(endless, whole_below=1000, max_line=2000).error == "more than 2000 bytes"
    assert endless.largest == 2001


def test_wrong_settings_are_refused():
    for settings in ({"whole_below": -1}, {"max_line": 0}):
        with pytest.raises(ValueError, match="must"):
            check_lines(io.BytesIO(), **settings)


def test_the_variants_of_the_benchmark_agree():
    data = SUITE.datasets["small"]()
    results = []
    for variant in SUITE.variants:
        upload = variant.setup(data)
        results.append(variant.run(upload))
        variant.teardown(upload)
    assert results == [LinesVerdict(200)] * 3
