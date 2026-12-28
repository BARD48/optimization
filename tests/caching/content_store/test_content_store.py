import os
import random
import threading
import time

import pytest

from velopt.caching.content_store import ContentStore, optimized
from velopt.caching.content_store.baseline import PlainFiles

HEADER = optimized._HEADER


@pytest.fixture
def store(tmp_path):
    return ContentStore(tmp_path, "results", version="1", max_bytes=100_000)


def files(store):
    folder = store._folder
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


def fill(store, number, size, age=0.0):
    """One entry of ``size`` bytes on disk, written ``age`` seconds ago."""
    key = store.key(b"%d" % number, {})
    assert store.put(key, bytes(size - HEADER))
    moment = time.time() - age
    os.utime(store._path(key), (moment, moment))
    return key


@pytest.mark.parametrize("data", [b"", b"x", b"\r\n\x1a\0", bytes(range(256)) * 50])
def test_what_was_stored_comes_back(store, data):
    key = store.key(b"content", {"a": 1})
    assert store.get(key) is None
    assert store.put(key, data)
    assert store.get(key) == data
    assert files(store) == [f"{key}.entry"]


def test_a_new_object_finds_the_entries_of_an_earlier_one(tmp_path, store):
    assert store.get_or_compute(b"c", {}, lambda: b"result") == b"result"
    later = ContentStore(tmp_path, "results", version="1", max_bytes=100_000)
    assert later.get_or_compute(b"c", {}, lambda: b"computed again") == b"result"


def test_everything_the_result_depends_on_changes_the_key(tmp_path, store):
    newer = ContentStore(tmp_path, "results", version="2", max_bytes=100_000)
    keys = [
        store.key(b"c", {}),
        store.key(b"d", {}),
        store.key(b"", {}),
        store.key(b"c", {"a": 1}),
        store.key(b"c", {"a": "1"}),
        store.key(b"c", {"a": True}),
        store.key(b"c", {"a": None}),
        store.key(b"c", {"a": 1, "b": 1}),
        store.key(b"}]c", {}),
        newer.key(b"c", {}),
    ]
    assert len(set(keys)) == len(keys)
    assert store.key(b"c", {"a": 1, "b": 2}) == store.key(bytearray(b"c"), {"b": 2, "a": 1})
    with pytest.raises(TypeError):
        store.key(b"c", {"a": object()})


def test_the_usual_files_forget_settings_and_trust_torn_files(tmp_path):
    plain = PlainFiles(tmp_path)
    assert plain.get_or_compute(b"c", {"a": 1}, lambda: b"one") == b"one"
    assert plain.get_or_compute(b"c", {"a": 2}, lambda: b"two") == b"one"
    next(tmp_path.iterdir()).write_bytes(b"o")
    assert plain.get_or_compute(b"c", {"a": 1}, lambda: b"one") == b"o"


def test_a_file_cut_off_anywhere_is_a_miss(store):
    key = store.key(b"c", {})
    store.put(key, b"0123456789")
    path = store._path(key)
    whole = path.read_bytes()
    for length in range(len(whole)):
        path.write_bytes(whole[:length])
        assert store.get(key) is None
    path.write_bytes(whole)
    assert store.get(key) == b"0123456789"


def test_a_changed_byte_is_a_miss_and_the_entry_is_written_again(store):
    key = store.key(b"c", {})
    store.put(key, b"0123456789")
    path = store._path(key)
    whole = path.read_bytes()
    for place in (0, len(whole) // 2, len(whole) - 1):
        path.write_bytes(whole[:place] + bytes([whole[place] ^ 1]) + whole[place + 1 :])
        assert store.get(key) is None
    path.write_bytes(whole + b"more")
    assert store.get(key) is None
    assert store.get_or_compute(b"c", {}, lambda: b"new") == b"new"
    assert store.get(key) == b"new"


def test_a_failed_computation_stores_nothing(store):
    def fail():
        raise RuntimeError("no result")

    with pytest.raises(RuntimeError, match="no result"):
        store.get_or_compute(b"c", {}, fail)
    assert files(store) == []


@pytest.mark.parametrize("broken", ["mkdir", "mkstemp", "replace"])
def test_a_write_that_fails_only_loses_the_reuse(store, monkeypatch, broken):
    def fail(*arguments, **options):
        raise OSError(28, "No space left on device")

    if broken == "mkdir":
        monkeypatch.setattr(optimized.Path, "mkdir", fail)
    elif broken == "mkstemp":
        monkeypatch.setattr(optimized.tempfile, "mkstemp", fail)
    else:
        monkeypatch.setattr(optimized.os, "replace", fail)
    assert store.get_or_compute(b"c", {}, lambda: b"result") == b"result"
    assert not store.put(store.key(b"c", {}), b"result")
    monkeypatch.undo()
    assert files(store) == []
    assert store.get(store.key(b"c", {})) is None


def test_the_place_of_the_folder_is_taken_by_a_file(tmp_path, store):
    (tmp_path / "results").write_text("in the way")
    key = store.key(b"c", {})
    assert store.get(key) is None and not store.put(key, b"x") and store.prune() == 0


def test_a_writer_that_dies_before_the_rename_leaves_no_entry(store, monkeypatch):
    class Killed(BaseException):
        pass

    def die(*_):
        raise Killed

    monkeypatch.setattr(optimized.os, "replace", die)
    key = store.key(b"c", {})
    with pytest.raises(Killed):
        store.put(key, b"x")
    monkeypatch.undo()
    assert store.get(key) is None
    (orphan,) = files(store)
    assert orphan.endswith(".part")
    assert store.prune() == 0  # it may belong to a writer that is still at work
    old = time.time() - 3_601
    os.utime(store._folder / orphan, (old, old))
    assert store.prune() == 1 and files(store) == []


def test_old_entries_are_not_returned_and_go_first(tmp_path):
    store = ContentStore(tmp_path, "r", version="1", max_bytes=10_000, max_age=100)
    old, young = fill(store, 1, 200, age=101), fill(store, 2, 200, age=50)
    assert store.get(old) is None and store.get(young) is not None
    assert store.prune() == 1
    assert files(store) == [f"{young}.entry"]


def test_then_the_oldest_go_until_the_budget_is_met(tmp_path):
    store = ContentStore(tmp_path, "r", version="1", max_bytes=8_000)
    order = [3, 1, 4, 0, 2]
    keys = {number: fill(store, number, 1_000, age=100 * number) for number in order}
    store._max_bytes = 3_000
    assert store.prune() == 2
    assert {n for n, key in keys.items() if store.get(key) is not None} == {0, 1, 2}
    assert store.prune() == 0


def test_put_keeps_the_folder_near_its_budget(tmp_path):
    store = ContentStore(tmp_path, "r", version="1", max_bytes=8_000)
    for number in range(30):
        fill(store, number, 800)
        used = sum(path.stat().st_size for path in store._folder.iterdir())
        assert used <= 8_000 + 1_000 + 800
    assert not store.put(store.key(b"big", {}), bytes(8_000))
    assert store.put(store.key(b"fits", {}), bytes(8_000 - HEADER))


def test_the_entry_just_written_stays_even_if_others_seem_newer(tmp_path):
    store = ContentStore(tmp_path, "r", version="1", max_bytes=3_000)
    for number in range(20):
        key = fill(store, number, 900, age=-30)  # all of them later than the next one
        assert store.get(key) is not None


def test_namespaces_have_budgets_of_their_own(tmp_path):
    small = ContentStore(tmp_path, "small", version="1", max_bytes=1_000)
    other = ContentStore(tmp_path, "other", version="1", max_bytes=100_000)
    key = fill(other, 1, 900, age=1_000)
    for number in range(20):
        fill(small, number, 500)
    small.prune()
    assert other.get(key) is not None and small.get(key) is None
    assert len(files(small)) == 2


def test_other_files_in_the_folder_are_left_alone(tmp_path, store):
    fill(store, 1, 100)
    note = store._folder / "note.txt"
    note.write_text("mine")
    os.utime(note, (0, 0))
    store._max_bytes = 1
    store.prune()
    assert files(store) == ["note.txt"]


def link(target, path, directory=False):
    try:
        os.symlink(target, path, target_is_directory=directory)
    except OSError:
        pytest.skip("this system does not let us create symbolic links")


def test_an_entry_that_is_a_link_is_not_followed(tmp_path, store):
    key = fill(store, 1, 100)
    entry, outside = store._path(key), tmp_path / "outside"
    os.replace(entry, outside)
    link(outside, entry)
    assert store.get(key) is None
    assert store.put(key, b"new") and store.get(key) == b"new"
    assert outside.stat().st_size == 100  # the link was replaced, not what it pointed to
    entry.unlink()
    link(outside, entry)
    store._max_bytes = 1
    store.prune()
    assert outside.exists()


def test_a_folder_that_is_a_link_is_not_used(tmp_path, store):
    elsewhere = tmp_path / "elsewhere"
    key = fill(ContentStore(tmp_path, "elsewhere", version="1", max_bytes=9_000), 1, 100)
    link(elsewhere, tmp_path / "results", directory=True)
    store._max_bytes = 50
    assert store.get(key) is None and not store.put(key, b"") and store.prune() == 0
    assert len(list(elsewhere.iterdir())) == 1


@pytest.mark.skipif(os.name != "nt", reason="junctions exist on Windows only")
def test_a_folder_that_is_a_junction_is_not_used(tmp_path, store):
    winapi = pytest.importorskip("_winapi")
    key = fill(ContentStore(tmp_path, "elsewhere", version="1", max_bytes=9_000), 1, 100)
    winapi.CreateJunction(str(tmp_path / "elsewhere"), str(tmp_path / "results"))
    store._max_bytes = 50
    assert store.get(key) is None and not store.put(key, b"") and store.prune() == 0
    assert len(list((tmp_path / "elsewhere").iterdir())) == 1


@pytest.mark.parametrize("key", ["", "abc", "../" + "a" * 61, "A" * 64, "a" * 64 + "\n"])
def test_only_keys_are_accepted(store, key):
    for call in (lambda: store.get(key), lambda: store.put(key, b"x")):
        with pytest.raises(ValueError, match="made by key"):
            call()


@pytest.mark.parametrize("name", ["", "A", "a/b", "..", "-a", "a.b", "a" * 65, "a\n"])
def test_wrong_namespaces_are_refused(tmp_path, name):
    with pytest.raises(ValueError, match="namespace"):
        ContentStore(tmp_path, name, version="1", max_bytes=10)


@pytest.mark.parametrize("option", ["max_bytes", "max_age", "orphan_age"])
def test_wrong_limits_are_refused(tmp_path, option):
    with pytest.raises(ValueError, match="above 0"):
        ContentStore(tmp_path, "a", version="1", **{"max_bytes": 10, option: 0})


def test_many_writers_and_readers_of_few_keys(tmp_path):
    contents = {number: random.Random(number).randbytes(3_000) for number in range(3)}
    start, wrong = threading.Barrier(6), []

    def work(seed):
        store = ContentStore(tmp_path, "r", version="1", max_bytes=100_000)  # as in a process each
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(25):
            number = pick.randrange(3)
            key = store.key(b"%d" % number, {})
            if pick.random() < 0.5:
                store.put(key, contents[number])
            found = store.get(key)
            if found not in (None, contents[number]):
                wrong.append(number)
        store.prune()

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []
    names = [path.name for path in (tmp_path / "r").iterdir()]
    assert all(name.endswith(".entry") for name in names) and 1 <= len(names) <= 3
