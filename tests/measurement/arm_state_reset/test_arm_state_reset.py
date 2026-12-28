import os
import shutil
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

from velopt.measurement.arm_state_reset import StateDiffers, fresh_state, optimized, state_digest
from velopt.measurement.arm_state_reset.baseline import run_back_to_back
from velopt.measurement.arm_state_reset.benchmark import SUITE


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A folder with data; snapshots go next to it, so that leftovers can be seen."""
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr("tempfile.tempdir", str(temporary))
    folder = tmp_path / "store"
    (folder / "deep" / "empty").mkdir(parents=True)
    (folder / "a.txt").write_text("one")
    (folder / "deep" / "b.bin").write_bytes(b"\0\1\2")
    return folder


def content(folder):
    return {
        item.relative_to(folder).as_posix(): item.read_bytes() if item.is_file() else None
        for item in folder.rglob("*")
    }


def leftovers(store):
    return list((store.parent / "temporary").iterdir())


def spoil(folder):
    (folder / "a.txt").write_text("changed")
    (folder / "new.txt").write_text("new")
    shutil.rmtree(folder / "deep")
    (folder / "deep").write_text("now a file")


def test_every_arm_starts_from_the_same_state(store):
    before, seen = content(store), []
    with fresh_state(store) as state:
        for _ in range(3):
            seen.append((state.restore(), content(store)))
            spoil(store)
        assert state.restored == 3
    assert seen == [(state_digest(store), before)] * 3
    assert content(store) == before and leftovers(store) == []


def test_an_error_in_the_block_restores_the_original(store):
    before = content(store)
    with pytest.raises(KeyError), fresh_state(store):
        spoil(store)
        raise KeyError("x")
    assert content(store) == before and leftovers(store) == []


def test_caches_are_reset_after_the_data(store):
    cache, order = {"a": 1}, []

    def reset():
        order.append((store / "a.txt").read_text())
        cache.clear()

    with fresh_state(store, resets=[reset]) as state:
        assert cache == {"a": 1}
        for _ in range(2):
            state.restore()
            assert cache == {}
            cache["a"] = 2
            spoil(store)
    assert cache == {} and order == ["one"] * 3


def test_a_single_file(store):
    file = store / "a.txt"
    with fresh_state(file) as state:
        file.unlink()
        state.restore()
        assert file.read_text() == "one"
        file.write_text("two")
    assert file.read_text() == "one" and (store / "deep" / "b.bin").exists()


def rows(file):
    with closing(sqlite3.connect(file)) as connection:
        return [value for (value,) in connection.execute("SELECT value FROM t ORDER BY value")]


def insert(file, value):
    with closing(sqlite3.connect(file)) as connection, connection:
        connection.execute("PRAGMA synchronous=OFF")
        connection.execute("INSERT INTO t VALUES (?)", (value,))


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
def test_a_database(tmp_path, journal):
    file = tmp_path / "data.db"
    with closing(sqlite3.connect(file)) as connection, connection:
        connection.execute(f"PRAGMA journal_mode={journal}")
        connection.execute("CREATE TABLE t (value)")
    insert(file, 1)
    with fresh_state(file) as state:
        for value in (2, 3):
            state.restore()
            insert(file, value)
            assert rows(file) == [1, value]
    assert rows(file) == [1]


def test_rows_that_are_only_in_the_log_belong_to_the_state(tmp_path):
    file, copy = tmp_path / "data.db", tmp_path / "copy.db"
    with closing(sqlite3.connect(file)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA wal_autocheckpoint=0")
        connection.execute("CREATE TABLE t (value)")
        connection.execute("INSERT INTO t VALUES (1)")
        connection.commit()
        # A program that died leaves its log behind. Copying now gives the same files.
        for ending in ("", "-wal"):
            shutil.copyfile(f"{file}{ending}", f"{copy}{ending}")
    assert Path(f"{copy}-wal").stat().st_size > 0
    with fresh_state(copy) as state:
        insert(copy, 2)  # reads the log, moves it into the file and removes it
        state.restore()
        assert rows(copy) == [1]
    assert rows(copy) == [1]


def test_the_digest_depends_on_names_and_contents_only(tmp_path):
    names = ["b.txt", "a.txt", "c/d.txt", "ab/c.txt"]
    for folder, order in (("one", names), ("two", names[::-1])):
        for name in order:
            file = tmp_path / folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(name)
    one, two = tmp_path / "one", tmp_path / "two"
    os.utime(two / "a.txt", (1, 1))
    assert state_digest(one) == state_digest(two)
    (two / "a.txt").rename(two / "a2.txt")
    assert state_digest(one) != state_digest(two)
    (two / "a2.txt").rename(two / "a.txt")
    (two / "empty").mkdir()
    assert state_digest(one) != state_digest(two)


def test_the_order_of_listing_does_not_matter(store, monkeypatch):
    expected, listing = state_digest(store), optimized._entries
    monkeypatch.setattr(optimized, "_entries", lambda path: listing(path)[::-1])
    assert state_digest(store) == expected


def test_a_start_that_differs_is_refused(store):
    def meddle():
        (store / "a.txt").write_text("somebody writes")

    with pytest.raises(StateDiffers) as caught, fresh_state(store, resets=[meddle]) as state:
        state.restore()
    assert "original data is kept in" in caught.value.__notes__[0]


def test_when_the_original_cannot_be_restored_the_snapshot_is_kept(store, monkeypatch):
    before = content(store)

    def refuse(*_):
        raise PermissionError("in use")

    with pytest.raises(PermissionError) as caught, fresh_state(store):
        spoil(store)
        monkeypatch.setattr(optimized, "_copy", refuse)
    (holder,) = leftovers(store)
    assert str(holder / "snapshot") in caught.value.__notes__[0]
    assert content(holder / "snapshot") == before


def test_a_snapshot_that_cannot_be_taken_changes_nothing(store, monkeypatch):
    before = content(store)

    def half(source, target):
        target.mkdir()

    monkeypatch.setattr(optimized, "_copy", half)
    with pytest.raises(StateDiffers, match="snapshot"), fresh_state(store):
        raise AssertionError("must not run")
    assert content(store) == before and leftovers(store) == []


def test_the_path_must_exist(tmp_path):
    with pytest.raises(FileNotFoundError), fresh_state(tmp_path / "missing"):
        pass
    empty = tmp_path / "empty"
    empty.mkdir()
    with fresh_state(empty):
        (empty / "x").write_text("x")
    assert list(empty.iterdir()) == []


@pytest.mark.skipif(sys.platform == "win32", reason="links need special rights on Windows")
def test_links_stay_links(store):
    (store / "link").symlink_to("a.txt")
    (store / "folder-link").symlink_to(store.parent)
    with fresh_state(store) as state:
        (store / "link").unlink()
        state.restore()
        assert os.readlink(store / "link") == "a.txt"
        assert (store / "folder-link").is_symlink()
    assert (store.parent / "temporary").exists()


def test_the_usual_way_inherits():
    data = []
    results = run_back_to_back({name: lambda: data.append(1) or len(data) for name in "ab"})
    assert results == {"a": 1, "b": 2}
    plan = SUITE.datasets["small"]()
    inherited, fresh = (variant.run(plan) for variant in SUITE.variants)
    assert SUITE.equivalent(inherited, fresh)
    assert inherited.rows_read == (750, 1000, 1250) and fresh.rows_read == (750, 750, 750)
