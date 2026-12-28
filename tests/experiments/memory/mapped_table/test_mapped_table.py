import os
import random
import struct
import sys
import threading

import pytest

from experiments.memory.mapped_table import MappedTable, TableError, optimized, write_table
from experiments.memory.mapped_table.baseline import LoadedTable

ROWS = [(1.0, -2.5), (0.0, float("inf")), (3.25, 1e30)]


@pytest.fixture
def path(tmp_path):
    write_table(tmp_path / "a.table", ROWS, 2)
    return tmp_path / "a.table"


@pytest.mark.parametrize("double", [False, True])
@pytest.mark.parametrize("columns", [1, 3, 17])
def test_the_rows_are_those_of_the_loaded_table(tmp_path, columns, double):
    pick = random.Random(columns)
    rows = [[pick.uniform(-1e9, 1e9) for _ in range(columns)] for _ in range(300)]
    path = tmp_path / "numbers"
    assert write_table(path, iter(rows), columns, double=double) == 300
    wanted = [pick.randrange(300) for _ in range(500)] + [0, 299, 0]
    loaded = LoadedTable(path)
    with MappedTable(path) as table:
        assert table.rows(wanted) == loaded.rows(wanted)
        assert len(table) == len(loaded) == 300 and table.columns == columns
        if double:
            assert table.rows(range(300)) == [tuple(row) for row in rows]


def test_single_rows(path):
    with MappedTable(path) as table:
        assert table[0] == ROWS[0] and table[1] == ROWS[1]
        assert table[2] == pytest.approx(ROWS[2])
        assert table.rows([]) == []


@pytest.mark.parametrize("number", [-1, 3, 10**30])
def test_numbers_outside_the_table_are_refused(path, number):
    with MappedTable(path) as table:
        with pytest.raises(IndexError, match="of a table with 3 rows"):
            table[number]
        with pytest.raises(IndexError):
            table.rows([0, number])


def test_a_repeated_number_is_read_once(path, monkeypatch):
    read, real = [], MappedTable.__getitem__
    monkeypatch.setattr(
        MappedTable, "__getitem__", lambda self, number: read.append(number) or real(self, number)
    )
    with MappedTable(path) as table:
        rows = table.rows([2, 0, 2, 2, 0])
    assert read == [0, 2]  # in the order of the file
    assert rows == [rows[0], rows[1], rows[0], rows[0], rows[1]]


def test_after_closing_the_file_is_free_and_the_table_is_not_used(path):
    table = MappedTable(path)
    row = table[0]
    table.close()
    table.close()
    for use in (lambda: table[0], lambda: table.rows([0])):
        with pytest.raises(ValueError, match="closed"):
            use()
    os.replace(path, path.with_name("b.table"))  # Windows refuses this while it is mapped
    path.with_name("b.table").unlink()
    assert row == ROWS[0]


def test_the_file_is_released_after_an_error_too(path):
    with pytest.raises(KeyError), MappedTable(path):
        raise KeyError("in the block")
    path.unlink()


def test_an_empty_table(tmp_path):
    assert write_table(tmp_path / "empty", [], 4) == 0
    with MappedTable(tmp_path / "empty") as table:
        assert len(table) == 0 and table.rows([]) == []
        with pytest.raises(IndexError):
            table[0]


def damaged(path, change):
    path.write_bytes(change(path.read_bytes()))
    with pytest.raises(TableError) as caught:
        MappedTable(path)
    path.unlink()  # nothing holds the file after a refusal
    return str(caught.value)


def test_a_file_that_is_not_the_table_it_says_is_refused(path):
    whole = path.read_bytes()
    other = b">" if sys.byteorder == "little" else b"<"
    for change, reason in [
        (lambda d: d[:10], "too short"),
        (lambda d: b"", "too short"),
        (lambda d: b"X" + d[1:], "not a table"),
        (lambda d: d[:6] + b"q" + d[7:], "not a table"),
        (lambda d: d[:7] + other + d[8:], "byte order"),
        (lambda d: d[:8] + struct.pack("<Q", 0) + d[16:], "not a table"),
        (lambda d: d[:-1], "its header says"),
        (lambda d: d + b"\0", "its header says"),
        (lambda d: d[:16] + struct.pack("<Q", 2**64 - 1) + d[24:], "its header says"),
    ]:
        path.write_bytes(whole)
        assert reason in damaged(path, change)
    with pytest.raises(FileNotFoundError):
        MappedTable(path)


def test_the_header_is_as_described(path):
    data = path.read_bytes()
    assert optimized._HEADER.size == 24  # a multiple of 8, so the numbers are aligned
    assert data[:6] == b"TABLE1" and data[6:7] == b"f"
    assert struct.unpack("<QQ", data[8:24]) == (2, 3)
    assert struct.unpack("=6f", data[24:])[:2] == ROWS[0]


def test_a_failed_write_keeps_the_old_file(path):
    before = path.read_bytes()

    def rows():
        yield (1.0, 2.0)
        yield (1.0,)

    with pytest.raises(ValueError, match="row 1 has 1 numbers"):
        write_table(path, rows(), 2)
    with pytest.raises(ValueError, match="column"):
        write_table(path, [], 0)
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_threads_read_the_same_table(tmp_path):
    rows = [(n, n + 0.5) for n in range(1000)]
    write_table(tmp_path / "t", rows, 2)
    results = []
    with MappedTable(tmp_path / "t") as table:

        def read(seed):
            numbers = random.Random(seed).choices(range(1000), k=500)
            results.append(table.rows(numbers) == [rows[n] for n in numbers])

        threads = [threading.Thread(target=read, args=(seed,)) for seed in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
            assert not thread.is_alive()
    assert results == [True] * 4
