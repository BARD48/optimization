import io
import os
import random
from decimal import Decimal

import pytest

from velopt.memory.streamed_table import RowError, baseline, transform_rows

TYPES = {"count": int, "price": float}
HARD = (
    "name,count,price\r\n"
    '"comma, inside",1,1.50\r\n'
    '"quote "" and\nline break",2,1e3\r\n'
    "ışık 漢字,,\r\n"
    ",,\r\n"
    "\r\n"
    ' space ,-7,0.1\r\n"",0,\r\n'
)


def both(text, types=TYPES, change=None):
    """Run both versions; they must write the same and return the same."""
    outputs = [io.StringIO(newline=""), io.StringIO(newline="")]
    rows = [
        transform(io.StringIO(text, newline=""), output, types, change)
        for transform, output in zip(
            (baseline.transform_rows, transform_rows), outputs, strict=True
        )
    ]
    assert rows[0] == rows[1]
    assert outputs[0].getvalue() == outputs[1].getvalue()
    return rows[1], outputs[1].getvalue()


def test_hard_cells_give_the_same_bytes():
    rows, text = both(HARD)
    assert rows == 5
    assert text == (
        'name,count,price\n"comma, inside",1,1.5\n"quote "" and\nline break",2,1000.0\n'
        "ışık 漢字,,\n space ,-7,0.1\n,0,\n"
    )


@pytest.mark.parametrize("seed", range(5))
def test_random_tables_give_the_same_bytes(seed):
    pick = random.Random(seed)
    lines = ["name,count,price\n"]
    for _ in range(pick.randrange(200)):
        name = "".join(pick.choices('ab ,"\n', k=pick.randrange(6))).replace('"', '""')
        count, price = pick.choice(("", pick.randrange(99))), pick.choice(("", pick.random()))
        lines.append(f'"{name}",{count},{price}\n')
        lines += pick.choices(([], [",,\n"], ["\n"]), k=1)[0]

    def change(row):
        if row[1] is None or row[1] % 3 == 0:
            return None
        row[2] = row[1] * (row[2] or 0)
        return [row[2], row[0]]

    both("".join(lines))
    both("".join(lines), change=change)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("", (0, "")), ("name,count,price\n", (0, "name,count,price\n")), (",,\n,,\n", (0, ",,\n"))],
)
def test_nothing_or_only_a_header(text, expected):
    assert both(text, {}) == expected


def test_the_end_is_where_the_data_ends():
    rows, text = both("a,b,c\n1,2,3\n" + ",,\n" * 5000, {"a": int})
    assert rows == 1 and text == "a,b,c\n1,2,3\n"


def test_types_may_be_anything_callable():
    both("sum,flag\n1.10,x\n", {"sum": Decimal, "flag": lambda text: text == "x"})


@pytest.mark.parametrize(
    ("body", "row", "reason"),
    [
        ("a,1,1\nb,two,1\n", 3, "column 'count'.*two"),
        ("a,1,1\n,,\nb,1,x\n", 4, "column 'price'"),
        ("a,1\n", 2, "it has 2 cells, the header 3"),
        ("a,1,1,1\n", 2, "it has 4 cells"),
        ('"line\nbreak",1,1\nb,x,1\n', 3, "count"),
        ('a,1,1\n"b"c,1,1\n', 3, "expected after"),
        ('a,1,1\n"never closed,1,1\n', 3, "end of data"),
    ],
)
def test_a_bad_row_is_reported_with_its_number(body, row, reason):
    with pytest.raises(RowError, match=reason) as caught:
        transform_rows(io.StringIO("name,count,price\n" + body), io.StringIO(), TYPES)
    assert caught.value.row == row and str(caught.value).startswith(f"row {row}: ")


def test_a_column_that_does_not_exist_is_reported():
    with pytest.raises(RowError, match="'cuont'") as caught:
        transform_rows(["count\n", "1\n"], io.StringIO(), {"cuont": int})
    assert caught.value.row == 1


def test_an_error_in_change_has_the_row_and_a_mistake_in_the_code_passes():
    def divide(row):
        return [1 // row[0]]

    with pytest.raises(RowError, match="change failed") as caught:
        transform_rows(["a\n", "1\n", "0\n"], io.StringIO(), {"a": int}, divide)
    assert caught.value.row == 3 and isinstance(caught.value.__cause__, ZeroDivisionError)
    with pytest.raises(TypeError):
        transform_rows(["a\n", "1\n"], io.StringIO(), {"a": int}, lambda row: row + 1)


def test_a_row_is_written_before_the_next_ones_are_read():
    read, ahead = 0, []

    def lines():
        nonlocal read
        yield "a\n"
        for number in range(100):
            read += 1
            yield f"{number}\n"

    class Target:
        written = 0

        def write(self, text):
            ahead.append(read - Target.written)
            Target.written += 1

    assert transform_rows(lines(), Target(), {"a": int}) == 100
    assert max(ahead) <= 1


def test_from_file_to_file_and_in_place(tmp_path):
    source, target = tmp_path / "in.csv", tmp_path / "out.csv"
    source.write_text(HARD, "utf-8", newline="")
    assert transform_rows(source, target, TYPES) == 5
    assert target.read_text("utf-8") == both(HARD)[1]
    assert transform_rows(str(source), str(source), TYPES) == 5
    assert source.read_bytes() == target.read_bytes()
    assert sorted(os.listdir(tmp_path)) == ["in.csv", "out.csv"]


@pytest.mark.parametrize("old", [None, "the old result"])
def test_after_an_error_the_folder_is_as_before(tmp_path, old):
    source, target = tmp_path / "in.csv", tmp_path / "out.csv"
    if old:
        target.write_text(old)
    before = sorted(os.listdir(tmp_path))
    with pytest.raises(RowError):
        transform_rows(["a\n", *["1\n"] * 5000, "x\n"], target, {"a": int})
    with pytest.raises(FileNotFoundError):
        transform_rows(source, target, {})

    def interrupted():
        yield "a\n"
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        transform_rows(interrupted(), target, {})
    assert sorted(os.listdir(tmp_path)) == before
    assert not old or target.read_text() == old


def test_bytes_that_are_not_text_are_a_row_error(tmp_path):
    source = tmp_path / "in.csv"
    source.write_bytes(b"a\n1\n\xff\xfe\n")
    with pytest.raises(RowError, match="decode"):
        transform_rows(source, tmp_path / "out.csv", {})
    assert os.listdir(tmp_path) == ["in.csv"]
