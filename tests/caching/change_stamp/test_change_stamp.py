import datetime
import random
import sqlite3
import threading
from decimal import Decimal

import pytest

from velopt.caching.change_stamp import StampedValue, UncoveredColumn, stamp_of
from velopt.caching.change_stamp.baseline import whole_row_stamp

COVERED = ("id", "version")


def stamp(rows, covered=COVERED, **options):
    return stamp_of(rows, columns=covered, covered=covered, **options)


@pytest.fixture
def database():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE item (id, version, body)")
    yield connection
    connection.close()


def test_every_kind_of_change_gives_another_stamp():
    rows = [(1, 1), (2, 1), (3, 1)]
    stamps = [
        stamp(rows),
        stamp([*rows, (4, 1)]),
        stamp(rows[:-1]),
        stamp([(1, 1), (2, 2), (3, 1)]),
        stamp([(1, 1), (4, 1), (3, 1)]),  # one deleted, one inserted
        stamp([(1, 2), (2, 1), (3, 0)]),  # the sum of the versions is the same
        stamp([*rows, (3, 1)]),  # a duplicate row
        stamp([]),
    ]
    assert len(set(stamps)) == len(stamps)


def test_the_order_of_rows_does_not_matter_and_the_kind_of_row_neither():
    rows = [(number, number % 3) for number in range(50)]
    assert stamp(rows) == stamp(reversed(rows)) == stamp(iter([list(row) for row in rows]))


def test_values_of_different_types_or_borders_are_different():
    covered = ("a", "b")
    rows = [
        [(1, 2)],
        [("1", 2)],
        [(1.0, 2)],
        [(None, 2)],
        [("None", 2)],
        [(b"1", 2)],
        [(Decimal(1), 2)],
        [(datetime.date(2024, 1, 2), 2)],
        [(datetime.datetime(2024, 1, 2), 2)],
        [("a, 'b", "c")],
        [("a", "b, 'c")],
        [("\ud800", "")],
        [("é", "")],
    ]
    assert len({stamp(one, covered) for one in rows}) == len(rows)


def test_a_column_nobody_declared_is_refused():
    columns = ("id", "version", "body", "language")
    with pytest.raises(UncoveredColumn, match="body, language"):
        stamp_of([], columns=columns, covered=COVERED)
    with pytest.raises(UncoveredColumn, match=r"ignored: language$"):
        stamp_of([], columns=columns, covered=COVERED, ignored=("body",))
    assert stamp_of([], columns=columns, covered=COVERED, ignored=("body", "language", "old"))


def test_other_mistakes_in_the_lists():
    with pytest.raises(ValueError, match="do not exist: version"):
        stamp_of([], columns=("id",), covered=COVERED)
    with pytest.raises(ValueError, match="do not exist"):
        stamp_of([], columns=("id",), covered=(), ignored=("id",))
    with pytest.raises(ValueError, match="3 values for 2"):
        stamp([(1, 2, 3)])


def test_random_changes_of_a_real_table(database):
    def read_stamp():
        columns = [c[0] for c in database.execute("SELECT * FROM item LIMIT 0").description]
        rows = database.execute("SELECT id, version FROM item")
        return stamp_of(rows, columns=columns, covered=COVERED, ignored=("body",))

    def read_rows():
        return sorted(database.execute("SELECT id, body FROM item"))

    value = StampedValue(read_stamp, lambda: (read_stamp(), read_rows()))
    pick, next_id, changes = random.Random(6), 0, 0
    value.get()
    for step in range(300):
        ids = [row[0] for row in database.execute("SELECT id FROM item")]
        action = pick.random()
        if action < 0.2 or not ids:
            database.execute("INSERT INTO item VALUES (?, 1, ?)", (next_id, f"new {step}"))
            next_id += 1
        elif action < 0.4:
            database.execute(
                "UPDATE item SET version = version + 1, body = ? WHERE id = ?",
                (f"edit {step}", pick.choice(ids)),
            )
        elif action < 0.5:
            database.execute("DELETE FROM item WHERE id = ?", (pick.choice(ids),))
        else:
            assert value.get() is value.get()
            continue
        changes += 1
        assert value.get() == read_rows()
    assert value.loads == changes + 1


class Source:
    """Rows and their version, with a place to change them in the middle of a read."""

    def __init__(self):
        self.version = 1
        self.error = None

    def stamp(self):
        if self.error:
            raise self.error
        return str(self.version)


def test_a_change_between_the_check_and_the_load():
    source = Source()

    def load():
        source.version = max(source.version, 2)  # somebody writes after the stamp was checked
        return source.stamp(), source.version

    value = StampedValue(source.stamp, load)
    assert value.get() == 2 and value.get() == 2
    assert value.loads == 1  # the stamp of the value counts, not the one that was checked


def test_a_change_between_stamp_and_rows_costs_a_load_but_is_not_missed():
    source, change = Source(), [True]

    def load():
        before = source.stamp()
        if change.pop():
            source.version += 1
        change.append(False)
        return before, source.version

    value = StampedValue(source.stamp, load)
    assert [value.get() for _ in range(3)] == [2, 2, 2]
    assert value.loads == 2


def test_rows_before_the_stamp_would_miss_it():
    source, change = Source(), [True]

    def wrong_order():
        rows = source.version
        if change.pop():
            source.version += 1
        return source.stamp(), rows

    value = StampedValue(source.stamp, wrong_order)
    assert [value.get() for _ in range(3)] == [1, 1, 1] and source.version == 2


def test_failures_reach_the_caller_and_keep_the_old_value():
    source, broken = Source(), [False]

    def load():
        if broken[0]:
            raise OSError("gone")
        return source.stamp(), source.version

    value = StampedValue(source.stamp, load)
    assert value.get() == 1
    source.error = ConnectionError("no stamp")
    with pytest.raises(ConnectionError):
        value.get()
    source.error, source.version, broken[0] = None, 2, True
    for _ in range(2):
        with pytest.raises(OSError, match="gone"):
            value.get()
    broken[0] = False
    assert value.get() == 2


def test_forget_and_a_value_that_is_none():
    value = StampedValue(lambda: "same", lambda: ("same", None))
    assert value.get() is None and value.get() is None and value.loads == 1
    value.forget()
    assert value.get() is None and value.loads == 2


def test_many_threads_share_one_load():
    start, results = threading.Barrier(8), []
    value = StampedValue(lambda: "same", lambda: ("same", object()))

    def work():
        start.wait(5)
        results.append(value.get())

    threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(results) == 8 and len(set(map(id, results))) == 1 and value.loads == 1


def test_the_usual_stamp_needs_every_value():
    rows = [(1, 1, "long text"), (2, 1, "another")]
    assert whole_row_stamp(rows) != whole_row_stamp([(1, 1, "long text"), (2, 1, "changed")])
