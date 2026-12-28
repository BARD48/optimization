import csv
import hashlib
import random

import pytest

from velopt.documents.carry_facts import baseline, is_unchanged, write_rows

HEADER = ("id", "note")
HARD = [
    (1, "plain"),
    (2, "comma, and ; more"),
    (3, "two\nlines"),
    (4, "windows\r\nlines"),
    (4, "a lone\rcarriage return"),
    (5, 'a "quote"'),
    (6, "çğış 漢字 🙂"),
    (7, None),
    (8, ""),
    ("",),
    (),
    (9, 1.5, True, "more cells than the header"),
]


def facts(result):
    return result.rows, result.size, result.sha256


def read_again(path):
    data = path.read_bytes()
    with path.open(encoding="utf-8", newline="") as file:
        rows = sum(1 for _ in csv.reader(file)) - 1
    return rows, len(data), hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("batch", [1, 2, 10, 11, 12, 1000])
def test_the_facts_are_those_of_reading_the_file_again(tmp_path, batch):
    ours = write_rows(tmp_path / "ours.csv", HEADER, HARD, batch=batch)
    usual = baseline.write_rows(tmp_path / "usual.csv", HEADER, HARD)
    assert facts(ours) == read_again(ours.path) == facts(usual)
    assert ours.rows == len(HARD)
    assert ours.path.read_bytes() == usual.path.read_bytes()


def test_random_tables(tmp_path):
    draw = random.Random(4)
    for number in range(30):
        rows = [
            ["".join(draw.choices('ab,"\n\r; ', k=draw.randrange(6))) for _ in range(3)]
            for _ in range(draw.randrange(8))
        ]
        result = write_rows(tmp_path / f"{number}.csv", HEADER, rows, batch=draw.randint(1, 5))
        assert facts(result) == read_again(result.path)
        with result.path.open(encoding="utf-8", newline="") as file:
            assert list(csv.reader(file))[1:] == rows


def test_an_empty_table_has_no_rows(tmp_path):
    result = write_rows(str(tmp_path / "empty.csv"), HEADER, [])
    assert result.rows == 0 and result.path.read_bytes() == b"id,note\r\n"
    assert is_unchanged(result)


def test_every_later_change_is_noticed(tmp_path):
    result = write_rows(tmp_path / "table.csv", HEADER, HARD)
    original = result.path.read_bytes()
    assert is_unchanged(result)
    for changed in (original + b"\n", original[:-1], original[:-3] + b"x\r\n", b""):
        result.path.write_bytes(changed)
        assert not is_unchanged(result)
    result.path.write_bytes(original)
    assert is_unchanged(result)
    result.path.unlink()
    assert not is_unchanged(result)


def test_an_error_in_the_rows_leaves_the_old_file_and_nothing_else(tmp_path):
    path = tmp_path / "table.csv"
    before = write_rows(path, HEADER, [(1, "old")])

    def rows():
        yield 1, "new"
        yield 2, "new"
        raise LookupError("the source is gone")

    with pytest.raises(LookupError):
        write_rows(path, HEADER, rows(), batch=1)
    assert [file.name for file in tmp_path.iterdir()] == ["table.csv"]
    assert is_unchanged(before)
    after = write_rows(path, HEADER, [(1, "newer")])
    assert is_unchanged(after) and not is_unchanged(before)


def test_the_name_appears_only_when_the_file_is_complete(tmp_path):
    path = tmp_path / "table.csv"

    def rows():
        for number in range(3):
            assert not path.exists()
            yield number, "x"

    assert write_rows(path, HEADER, rows(), batch=1).rows == 3
    assert [file.name for file in tmp_path.iterdir()] == ["table.csv"]


def test_rows_are_taken_batch_by_batch(tmp_path):
    taken, largest = [0], [0]

    class Cell:
        """Alive from the moment its row is made until its batch is written."""

        def __init__(self):
            taken[0] += 1
            largest[0] = max(largest[0], taken[0])

        def __del__(self):
            taken[0] -= 1

        def __str__(self):
            return "cell"

    result = write_rows(tmp_path / "t.csv", ["c"], ((Cell(),) for _ in range(100)), batch=10)
    assert result.rows == 100 and largest[0] <= 21


def test_wrong_arguments(tmp_path):
    with pytest.raises(ValueError, match="batch"):
        write_rows(tmp_path / "t.csv", HEADER, [], batch=0)
    with pytest.raises(FileNotFoundError):
        write_rows(tmp_path / "missing" / "t.csv", HEADER, [])
