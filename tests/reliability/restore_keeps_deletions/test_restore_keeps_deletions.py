import random
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone

import pytest

from velopt.reliability.restore_keeps_deletions import (
    DeletionsUnknown,
    RestoreTable,
    create_deletions,
    note_deletion,
    restore_without,
)

NOON = datetime(2030, 5, 6, 12, tzinfo=UTC)
SCHEMA = """
CREATE TABLE album (id INTEGER PRIMARY KEY, title TEXT);
CREATE TABLE photo (id INTEGER PRIMARY KEY, album_id INTEGER REFERENCES album, file TEXT);
CREATE TABLE comment (id TEXT PRIMARY KEY, photo_id INTEGER, answer_to TEXT, text TEXT);
"""
TABLES = (
    # Children first: the order must not matter.
    RestoreTable("comment", parents={"photo_id": "photo", "answer_to": "comment"}),
    RestoreTable("photo", parents={"album_id": "album"}, file="file"),
    RestoreTable("album"),
)


class Place:
    """A backup, an empty new database and the deletion records, each in its file."""

    def __init__(self, root):
        self.root = root
        self.backup, self.target = root / "backup.sqlite", root / "new.sqlite"
        self.records = root / "deletions.sqlite"
        self.old_files, self.files = root / "old files", root / "files"
        for path in (self.backup, self.target):
            with closing(sqlite3.connect(path)) as db:
                db.executescript(SCHEMA)
        with closing(sqlite3.connect(self.records)) as db:
            create_deletions(db)
        for folder in (self.old_files / "x", self.files):
            folder.mkdir(parents=True)
        self.fill(self.backup)
        for photo in range(1, 7):
            (self.old_files / f"x/{photo}.jpg").write_text(f"photo {photo}")

    def fill(self, path):
        """Albums 1 and 2 with the photos 1, 3, 5 and 2, 4, 6; each photo has a comment."""
        with closing(sqlite3.connect(path)) as db, db:
            db.executemany("INSERT INTO album VALUES (?, ?)", [(1, "one"), (2, "two")])
            for photo in range(1, 7):
                row = (photo, 2 - photo % 2, f"x/{photo}.jpg")
                db.execute("INSERT INTO photo VALUES (?, ?, ?)", row)
                db.execute("INSERT INTO comment VALUES (?, ?, NULL, 'hi')", (f"c{photo}", photo))

    def sql(self, path, statement, *values):
        with closing(sqlite3.connect(path)) as db, db:
            return db.execute(statement, values).fetchall()

    def delete(self, table, key, when=NOON, path=None):
        with closing(sqlite3.connect(path or self.records)) as db, db:
            create_deletions(db)
            note_deletion(db, table, key, when)

    def restore(self, **options):
        options = {"files": self.files, "backup_files": self.old_files, **options}
        deletions = options.pop("deletions", self.records)
        tables = options.pop("tables", TABLES)
        return restore_without(self.target, self.backup, deletions, tables, **options)

    def ids(self, table):
        return [key for (key,) in self.sql(self.target, f"SELECT id FROM {table} ORDER BY id")]

    def dump(self):
        with closing(sqlite3.connect(self.target)) as db:
            return list(db.iterdump()), self.names()

    def names(self):
        return sorted(path.name for path in self.files.rglob("*") if path.is_file())


@pytest.fixture
def place(tmp_path):
    return Place(tmp_path)


def test_without_deletions_everything_comes_back(place):
    result = place.restore()
    assert result.rows == {"comment": 6, "photo": 6, "album": 2}
    assert result.left_out == {"comment": 0, "photo": 0, "album": 0} and result.files == 6
    for table in ("album", "photo", "comment"):
        query = f"SELECT * FROM {table} ORDER BY id"
        assert place.sql(place.target, query) == place.sql(place.backup, query)
    assert (place.files / "x/3.jpg").read_text() == "photo 3"


def test_what_was_deleted_stays_away_with_all_that_depends_on_it(place):
    place.delete("album", 2)
    place.delete("photo", 5)
    place.delete("comment", "c1")
    result = place.restore()
    assert place.ids("album") == [1] and place.ids("photo") == [1, 3]
    assert place.ids("comment") == ["c3"]
    assert result.left_out == {"comment": 5, "photo": 4, "album": 1}
    assert place.names() == ["1.jpg", "3.jpg"]


def test_a_table_can_depend_on_itself(place):
    for number in range(2, 40):
        row = (f"a{number}", f"a{number - 1}" if number > 2 else "c1")
        place.sql(place.backup, "INSERT INTO comment VALUES (?, 1, ?, 're')", *row)
    place.delete("comment", "a20")
    place.restore()
    left = {key for key in place.ids("comment") if key.startswith("a")}
    assert left == {f"a{number}" for number in range(2, 20)}


def test_the_marks_are_in_the_restored_database(place):
    place.delete("album", 2)
    place.delete("another table", "x")
    place.restore()
    rows = place.sql(place.target, "SELECT * FROM deletion ORDER BY kind")
    stamp = "2030-05-06T12:00:00.000000+00:00"
    assert rows == [("album", 2, stamp), ("another table", "x", stamp)]


def test_running_it_again_changes_nothing(place):
    place.delete("album", 2)
    place.restore()
    before = place.dump()
    result = place.restore()
    assert place.dump() == before
    assert result.files == 0 and set(result.rows.values()) == {0}
    assert result.left_out == {"comment": 3, "photo": 3, "album": 1}


def test_a_database_in_use_keeps_what_it_has(place):
    """The records are in the database itself; an earlier full restore brought photos back."""
    place.fill(place.target)
    place.sql(place.target, "UPDATE album SET title = 'newer' WHERE id = 1")
    place.sql(place.target, "DELETE FROM photo WHERE id = 3")
    place.sql(place.target, "INSERT INTO photo VALUES (9, 1, 'later.jpg')")
    (place.files / "x").mkdir()
    for name in ("x/4.jpg", "later.jpg"):
        (place.files / name).write_text("in use")
    place.delete("album", 2, path=place.target)
    result = place.restore(deletions=place.target)
    assert result.rows == {"comment": 0, "photo": 1, "album": 0}
    assert place.sql(place.target, "SELECT * FROM album") == [(1, "newer")]
    assert place.ids("photo") == [1, 3, 5, 9] and place.ids("comment") == ["c1", "c3", "c5"]
    assert place.names() == ["1.jpg", "3.jpg", "5.jpg", "later.jpg"]


def test_a_file_that_another_row_names_stays(place):
    place.sql(place.backup, "UPDATE photo SET file = 'x/2.jpg' WHERE id = 1")
    place.delete("photo", 2)
    place.restore()
    assert "2.jpg" in place.names() and place.ids("photo") == [1, 3, 4, 5, 6]


def test_keys_match_whatever_type_they_were_recorded_with(place):
    place.sql(place.backup, "INSERT INTO comment VALUES ('77', 1, NULL, '')")
    place.delete("album", "2")
    place.delete("comment", 77)
    place.restore()
    assert place.ids("album") == [1] and "77" not in place.ids("comment")


@pytest.mark.parametrize("loss", ["no file", "no table", "damaged", "older than the backup"])
def test_without_the_records_nothing_is_restored(place, loss):
    match loss:
        case "no file":
            place.records.unlink()
        case "no table":
            place.sql(place.records, "DROP TABLE deletion")
        case "damaged":
            place.records.write_bytes(b"x" * 5000)
        case "older than the backup":
            place.delete("album", 7, path=place.backup, when=NOON + timedelta(seconds=1))
            place.delete("album", 2)
    before = place.dump()
    with pytest.raises(DeletionsUnknown):
        place.restore()
    assert place.dump() == before
    if loss == "no file":
        assert not place.records.exists()


def test_records_that_go_on_from_the_backup_are_fine(place):
    zone = timezone(timedelta(hours=5))
    place.delete("album", 7, path=place.backup, when=NOON.astimezone(zone))
    place.delete("album", 2, when=NOON + timedelta(minutes=1))  # number 7 is no longer kept
    assert place.restore().rows["album"] == 1


def test_a_missing_file_in_the_backup_undoes_everything(place):
    (place.old_files / "x/6.jpg").unlink()
    place.delete("album", 1)
    with pytest.raises(FileNotFoundError):
        place.restore()
    assert place.ids("album") == [] and place.ids("photo") == []
    place.delete("photo", 6)
    assert place.restore().rows["photo"] == 2


def test_a_run_that_stopped_before_the_files_were_removed_is_finished(place):
    place.delete("album", 2)
    place.restore()
    (place.files / "x/2.jpg").write_text("still there")
    place.restore()
    assert place.names() == ["1.jpg", "3.jpg", "5.jpg"]


def test_a_forgotten_dependency_is_noticed(place):
    place.delete("album", 2)
    tables = [RestoreTable("comment"), RestoreTable("photo", file="file"), RestoreTable("album")]
    with pytest.raises(sqlite3.IntegrityError):
        place.restore(tables=tables)
    assert place.ids("photo") == []


def test_every_table_needs_a_decision(place):
    place.sql(place.backup, "CREATE TABLE extra (id INTEGER)")
    with pytest.raises(ValueError, match="extra"):
        place.restore()
    place.restore(leave_out=["extra"])


def test_a_backup_of_an_older_schema(place):
    place.sql(place.backup, "DROP TABLE comment")
    place.sql(place.target, "ALTER TABLE album ADD COLUMN colour TEXT DEFAULT 'red'")
    place.sql(place.target, "INSERT INTO comment VALUES ('new', 2, NULL, '')")
    place.delete("album", 2)
    assert place.restore().rows == {"comment": 0, "photo": 3, "album": 1}
    assert place.sql(place.target, "SELECT * FROM album") == [(1, "one", "red")]
    assert place.ids("comment") == []


def test_unusual_names(tmp_path):
    name, key = "a `b` \"c\" {d} 'e'", "the key"
    for path in ("old", "new"):
        with closing(sqlite3.connect(tmp_path / path)) as db, db:
            quoted = "`" + name.replace("`", "``") + "`"
            db.execute(f"CREATE TABLE {quoted} (`{key}` INTEGER PRIMARY KEY)")
            create_deletions(db)
            if path == "old":
                db.execute(f"INSERT INTO {quoted} VALUES (1), (2)")
            else:
                note_deletion(db, name, 2, NOON)
    new, old = tmp_path / "new", tmp_path / "old"
    result = restore_without(new, old, new, [RestoreTable(name, key)])
    assert result.rows == {name: 1} and result.left_out == {name: 1}
    with pytest.raises(sqlite3.OperationalError):
        restore_without(new, old, new, [RestoreTable(name, "another")])


def test_the_backup_is_not_touched(place):
    place.sql(place.backup, "PRAGMA journal_mode = WAL")
    place.delete("album", 2)
    before = {path: path.read_bytes() for path in place.root.glob("backup*")}
    place.restore()
    assert {path: path.read_bytes() for path in place.root.glob("backup*")} == before


def test_random_deletions(tmp_path):
    pick = random.Random(3)
    for attempt in range(3):
        (tmp_path / str(attempt)).mkdir()
        place = Place(tmp_path / str(attempt))
        albums = {n for n in (1, 2) if pick.random() < 0.3}
        photos = {n for n in range(1, 7) if pick.random() < 0.3}
        for table, keys in (("album", albums), ("photo", photos)):
            for key in keys:
                place.delete(table, key)
        place.restore()
        left = [n for n in range(1, 7) if n not in photos and 2 - n % 2 not in albums]
        assert place.ids("photo") == left
        assert place.ids("comment") == [f"c{n}" for n in left]
        assert place.names() == [f"{n}.jpg" for n in left]


def test_wrong_arguments(place):
    with pytest.raises(ValueError, match="folder"):
        place.sql(place.backup, "UPDATE photo SET file = '../../x' WHERE id = 1")
        place.restore()
    with pytest.raises(ValueError, match="parents"):
        place.restore(tables=TABLES[:2])
    with pytest.raises(ValueError, match="backup_files"):
        place.restore(backup_files=None)
    with pytest.raises(ValueError, match="zone"):
        place.delete("album", 1, when=datetime(2030, 1, 1))
    place.target = place.root / "none.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        place.restore()
    assert not place.target.exists()
