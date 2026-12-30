import json
import shutil
import sqlite3
from contextlib import closing

import pytest

from velopt.reliability.restore_rehearsal import rehearse_restore, restore_backup, write_backup

NAMES = "SELECT file FROM document"


def sql(path, statement, *values):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(statement, values).fetchall()


@pytest.fixture
def app(tmp_path):
    """An application with a database and files in folders."""
    uploads = tmp_path / "uploads"
    (uploads / "2030").mkdir(parents=True)
    with closing(sqlite3.connect(tmp_path / "app.sqlite")) as db, db:
        db.execute("PRAGMA journal_mode = WAL")
        db.execute("CREATE TABLE document (id INTEGER PRIMARY KEY, title TEXT, file TEXT)")
        db.execute('CREATE TABLE "odd ""name" (a, b REAL, c BLOB)')
        db.execute("CREATE INDEX by_title ON document (title)")
        for number in range(1, 21):
            (uploads / "2030" / f"{number}.txt").write_bytes(b"page %d" % number)
            row = (number, f"document {number}", f"2030/{number}.txt")
            db.execute("INSERT INTO document VALUES (?, ?, ?)", row)
        db.execute("INSERT INTO document VALUES (99, 'without a file', NULL)")
        db.execute("""INSERT INTO "odd ""name" VALUES (1, 0.1, x'00ff'), (1, 0.1, x'00ff')""")
        db.execute("""INSERT INTO "odd ""name" VALUES (CAST(x'ff80' AS TEXT), 1e300, NULL)""")
    return tmp_path


@pytest.fixture
def backup(app):
    write_backup(app / "app.sqlite", app / "uploads", app / "backup", names=NAMES)
    return app / "backup"


@pytest.fixture
def scratch(tmp_path):
    (tmp_path / "scratch").mkdir()
    yield tmp_path / "scratch"
    assert list((tmp_path / "scratch").iterdir()) == [], "the throwaway place was not removed"


def contents(folder):
    return {path: path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def test_a_good_backup_is_restored_and_nothing_is_touched(app, backup, scratch):
    before = contents(app)
    result = rehearse_restore(backup, scratch=scratch)
    assert result.ok and result.problems == ()
    assert (result.rows, result.files) == (24, 20)
    assert contents(app) == before


def drop(path):
    path.unlink()


def shorten(path):
    path.write_bytes(path.read_bytes()[:-1])


def flip(path):
    raw = bytearray(path.read_bytes())
    raw[-1] ^= 1
    path.write_bytes(raw)


@pytest.mark.parametrize(
    ("damage", "words"),
    [
        (lambda b: drop(b / "files/2030/7.txt"), ["file '2030/7.txt' cannot be read"]),
        (lambda b: shorten(b / "files/2030/7.txt"), ["'2030/7.txt' has 5 bytes instead of 6"]),
        (lambda b: flip(b / "files/2030/7.txt"), ["'2030/7.txt' has other contents"]),
        (lambda b: shutil.rmtree(b / "files"), ["cannot be read"] * 20),
        (lambda b: drop(b / "data.sqlite"), ["the restore failed"]),
        (lambda b: (b / "data.sqlite").write_bytes(b""), ["not the same", "missing", "missing"]),
        (lambda b: (b / "data.sqlite").write_bytes(b"x" * 5000), ["cannot be read"]),
        (
            lambda b: sql(b / "data.sqlite", "UPDATE document SET title = 'x' WHERE id = 3"),
            ["table 'document' has other values in its 21 rows"],
        ),
        (
            lambda b: sql(b / "data.sqlite", "DELETE FROM document WHERE id = 3"),
            ["table 'document' has 20 rows instead of 21"],
        ),
        (
            lambda b: sql(b / "data.sqlite", """UPDATE "odd ""name" SET a = '1' WHERE rowid = 1"""),
            ["has other values in its 3 rows"],
        ),
        (lambda b: sql(b / "data.sqlite", "DROP INDEX by_title"), ["indexes"]),
        (lambda b: drop(b / "manifest.json"), ["no usable manifest"]),
        (lambda b: shorten(b / "manifest.json"), ["no usable manifest"]),
        (lambda b: (b / "manifest.json").write_text("[]"), ["no usable manifest"]),
    ],
)
def test_planted_damage_is_found(backup, scratch, damage, words):
    damage(backup)
    result = rehearse_restore(backup, scratch=scratch)
    assert not result.ok
    assert len(result.problems) == len(words)
    for problem, word in zip(result.problems, words, strict=True):
        assert word in problem


def test_a_cut_database_is_found_at_any_length(backup, scratch):
    whole = (backup / "data.sqlite").read_bytes()
    for part in (1, 4, 7):
        (backup / "data.sqlite").write_bytes(whole[: len(whole) * part // 8])
        assert not rehearse_restore(backup, scratch=scratch).ok


def test_the_order_of_the_rows_does_not_matter(app, backup, scratch):
    def from_a_dump(source, place):
        restore_backup(source, place)
        with closing(sqlite3.connect(place / "data.sqlite")) as db, db:
            db.execute("CREATE TABLE copy AS SELECT * FROM document ORDER BY id DESC")
            db.execute("DELETE FROM document")
            db.execute("INSERT INTO document SELECT * FROM copy")
            db.execute("DROP TABLE copy")

    assert rehearse_restore(backup, from_a_dump, scratch=scratch).ok


def test_the_restore_that_is_rehearsed_is_yours(backup, scratch):
    def forgets_the_files(source, place):
        shutil.copyfile(source / "data.sqlite", place / "data.sqlite")

    assert len(rehearse_restore(backup, forgets_the_files, scratch=scratch).problems) == 20

    def breaks(source, place):
        (place / "half").write_text("x")
        raise RuntimeError("disk full")

    result = rehearse_restore(backup, breaks, scratch=scratch)
    assert result.problems == ("the restore failed: RuntimeError('disk full')",)

    def writes_into_the_backup(source, place):
        restore_backup(source, place)
        (source / "restored.log").write_text("x")

    result = rehearse_restore(backup, writes_into_the_backup, scratch=scratch)
    assert result.problems == ("the restore changed the backup itself",)


def test_an_interrupt_also_removes_the_throwaway_place(backup, scratch):
    def interrupted(source, place):
        restore_backup(source, place)
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        rehearse_restore(backup, interrupted, scratch=scratch)


def test_copy_and_manifest_are_of_one_snapshot_while_others_write(app, scratch):
    """A writer changes the database at every step that the backup takes."""
    writer = sqlite3.connect(app / "app.sqlite")
    writes = 0

    def write():
        nonlocal writes
        with writer:
            writer.execute("INSERT INTO document (title) VALUES ('later')")
            writer.execute("DELETE FROM document WHERE id = 1")
        writes += 1
        return

    class Watched(sqlite3.Connection):
        def execute(self, statement, *values):
            result = super().execute(statement, *values)
            if not statement.startswith("BEGIN"):
                write()
            return result

        def backup(self, target, **options):
            super().backup(target, **options)
            write()

    connect = sqlite3.connect

    def watched(path, **options):
        return connect(
            path, factory=Watched if options.get("uri") else sqlite3.Connection, **options
        )

    with closing(writer), pytest.MonkeyPatch.context() as patch:
        patch.setattr(sqlite3, "connect", watched)
        write()
        write_backup(app / "app.sqlite", app / "uploads", app / "busy", names=NAMES)
    assert writes > 4
    result = rehearse_restore(app / "busy", scratch=scratch)
    assert result.ok and result.files == 19 and result.rows == 24


def test_a_named_file_that_is_missing_leaves_no_finished_backup(app, scratch):
    (app / "uploads/2030/7.txt").unlink()
    with pytest.raises(FileNotFoundError):
        write_backup(app / "app.sqlite", app / "uploads", app / "backup", names=NAMES)
    result = rehearse_restore(app / "backup", scratch=scratch)
    assert "no usable manifest" in result.problems[0]


def test_names_must_stay_in_the_folder(app, backup, scratch):
    (app / "secret.txt").write_text("x")
    sql(app / "app.sqlite", "UPDATE document SET file = '../secret.txt' WHERE id = 1")
    with pytest.raises(ValueError, match="leads out"):
        write_backup(app / "app.sqlite", app / "uploads", app / "second", names=NAMES)
    manifest = json.loads((backup / "manifest.json").read_text())
    manifest["files"]["../../secret.txt"] = [1, "0"]
    (backup / "manifest.json").write_text(json.dumps(manifest))
    (problem,) = rehearse_restore(backup, scratch=scratch).problems
    assert "leads out" in problem


def test_a_backup_is_never_overwritten(app, backup):
    before = contents(backup)
    with pytest.raises(FileExistsError):
        write_backup(app / "app.sqlite", app / "uploads", backup, names=NAMES)
    assert contents(backup) == before
    with pytest.raises(sqlite3.OperationalError):
        write_backup(app / "no.sqlite", app / "uploads", app / "third", names=NAMES)
    assert not (app / "third").exists() and not (app / "no.sqlite").exists()


def test_an_application_without_files(app, scratch):
    write_backup(app / "app.sqlite", app / "none", app / "b", names="SELECT 1 WHERE 0")
    assert rehearse_restore(app / "b", scratch=scratch).ok
