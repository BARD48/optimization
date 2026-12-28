import pytest

from experiments.caching.count_fingerprint import FingerprintedValue, fingerprint_of
from velopt.caching.change_stamp import StampedValue, stamp_of


class Table:
    """Committed rows: name -> (time of change, version, text)."""

    def __init__(self):
        self.rows = {"a": (10, 1, "one"), "b": (20, 1, "two"), "c": (30, 1, "three")}
        self.by_fingerprint = FingerprintedValue(
            self.fingerprint, lambda: (self.fingerprint(), self.texts())
        )
        self.by_stamp = StampedValue(self.stamp, lambda: (self.stamp(), self.texts()))
        assert self.by_fingerprint.get() == self.by_stamp.get() == self.texts()

    def fingerprint(self):
        return fingerprint_of(moment for moment, _, _ in self.rows.values())

    def stamp(self):
        rows = [(name, version) for name, (_, version, _) in self.rows.items()]
        return stamp_of(rows, columns=("name", "version"), covered=("name", "version"))

    def texts(self):
        return {name: text for name, (_, _, text) in self.rows.items()}


@pytest.fixture
def table():
    return Table()


def test_the_fingerprint():
    assert fingerprint_of([]) == (0, None)
    assert fingerprint_of(iter([3, 9, 4])) == (3, 9)


def test_nothing_changed_means_no_load(table):
    for _ in range(5):
        assert table.by_fingerprint.get() == table.texts()
    assert table.by_fingerprint.loads == 1


@pytest.mark.parametrize("change", ["insert", "update", "delete", "delete all"])
def test_changes_it_sees(table, change):
    if change == "insert":
        table.rows["d"] = (5, 1, "even an older one")
    elif change == "update":
        table.rows["a"] = (40, 2, "edited")
    elif change == "delete":
        del table.rows["a"]
    else:
        table.rows.clear()
    assert table.by_fingerprint.get() == table.texts()


def missed(table):
    """The fingerprint is wrong, the stamp of names and versions is right."""
    return table.by_fingerprint.get() != table.texts() and table.by_stamp.get() == table.texts()


def test_it_misses_a_delete_together_with_an_insert(table):
    del table.rows["a"]
    table.rows["d"] = (15, 1, "restored from a backup")
    assert missed(table)


def test_it_misses_the_first_of_two_writers_that_is_visible_last(table):
    first = (40, 2, "written by the first")  # has its time, is not committed yet
    table.rows["b"] = (41, 2, "written by the second")
    assert table.by_fingerprint.get() == table.by_stamp.get() == table.texts()
    table.rows["a"] = first
    assert missed(table)


def test_it_misses_a_change_without_a_new_time(table):
    table.rows["a"] = (10, 2, "changed by hand")
    assert missed(table)


def test_a_missed_change_appears_with_the_next_one_that_is_seen(table):
    table.rows["a"] = (10, 2, "changed by hand")
    assert missed(table)
    table.rows["c"] = (50, 2, "edited")
    assert table.by_fingerprint.get() == table.texts()


def test_an_error_keeps_the_old_value():
    broken = [False]

    def load():
        if broken[0]:
            raise OSError("gone")
        return fingerprint_of([1]), "value"

    marks = [fingerprint_of([1])]
    value = FingerprintedValue(lambda: marks[-1], load)
    assert value.get() == "value"
    broken[0] = True
    marks.append(fingerprint_of([1, 2]))
    with pytest.raises(OSError, match="gone"):
        value.get()
    marks.pop()
    assert value.get() == "value"
