import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from velopt.memory.lazy_bodies import BodyChanged, BodyInfo, LazyBodies
from velopt.memory.lazy_bodies.baseline import FullBodies


@pytest.fixture
def folder(tmp_path):
    for number in range(5):
        (tmp_path / f"{number}.txt").write_bytes(bytes([number]) * 100)
    (tmp_path / "empty.txt").write_bytes(b"")
    (tmp_path / "other.dat").write_bytes(b"not listed")
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "leaf.txt").write_bytes(b"leaf")
    return tmp_path


@pytest.fixture
def opened(monkeypatch):
    """The names of all files whose content is read."""
    names, real = [], Path.read_bytes

    def counted(path):
        names.append(path.name)
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", counted)
    return names


@pytest.mark.parametrize("pattern", ["*.txt", "**/*.txt", "*", "nothing*"])
def test_it_shows_and_gives_what_the_full_collection_does(folder, pattern):
    lazy, full = LazyBodies(folder, pattern), FullBodies(folder, pattern)
    assert list(lazy) == list(full) and len(lazy) == len(full)
    for info in full:
        assert info.name in lazy and lazy.info(info.name) == info
        assert lazy.read(info.name) == full.read(info.name) == lazy.read(info.name)


def test_names_in_subfolders_use_slashes(folder):
    lazy = LazyBodies(str(folder), "**/*.txt")
    assert lazy.info("deep/leaf.txt").size == 4 and lazy.read("deep/leaf.txt") == b"leaf"


def test_listing_opens_nothing_and_reading_opens_one(folder, opened):
    lazy = LazyBodies(folder, "*.txt")
    assert [info.name for info in lazy] == [
        "0.txt",
        "1.txt",
        "2.txt",
        "3.txt",
        "4.txt",
        "empty.txt",
    ]
    assert isinstance(lazy.info("1.txt"), BodyInfo) and lazy.info("1.txt").size == 100
    assert opened == [] and lazy.cached_bytes == 0
    lazy.read("3.txt")
    lazy.read("3.txt")
    assert opened == ["3.txt"]


def test_the_bodies_kept_are_bounded_and_the_oldest_goes(folder, opened):
    lazy = LazyBodies(folder, "*.txt", max_cached_bytes=250)
    for name in ("0.txt", "1.txt", "0.txt", "2.txt"):
        lazy.read(name)
        assert lazy.cached_bytes <= 250
    assert opened == ["0.txt", "1.txt", "2.txt"]
    lazy.read("0.txt")  # used after 1, so it stayed
    assert opened == ["0.txt", "1.txt", "2.txt"]
    lazy.read("1.txt")
    assert opened[-1] == "1.txt" and lazy.cached_bytes == 200


@pytest.mark.parametrize("limit", [0, 99])
def test_a_body_above_the_limit_is_given_but_not_kept(folder, opened, limit):
    lazy = LazyBodies(folder, "*.txt", max_cached_bytes=limit)
    assert lazy.read("1.txt") == lazy.read("1.txt") == b"\1" * 100
    assert opened == ["1.txt", "1.txt"] and lazy.cached_bytes == 0


@pytest.mark.parametrize("read_before", [True, False])
@pytest.mark.parametrize("change", ["size", "time", "removed"])
def test_a_new_version_is_never_passed_off_as_the_indexed_one(folder, change, read_before):
    lazy, path = LazyBodies(folder, "*.txt"), folder / "2.txt"
    if read_before:
        lazy.read("2.txt")
    if change == "removed":
        path.unlink()
    else:
        path.write_bytes(b"x" * (100 if change == "time" else 101))
        later = lazy.info("2.txt").modified_ns + 5_000_000_000
        if change == "time":
            os.utime(path, ns=(later, later))
    for _ in range(2):
        with pytest.raises(BodyChanged, match=r"2\.txt"):
            lazy.read("2.txt")
    assert lazy.cached_bytes == 0
    assert lazy.read("1.txt") == b"\1" * 100
    if change != "removed":
        assert LazyBodies(folder, "*.txt").read("2.txt") == path.read_bytes()


def test_a_file_that_grows_while_it_is_read_is_noticed(folder, monkeypatch):
    lazy, real = LazyBodies(folder, "*.txt"), Path.read_bytes

    def read_and_grow(path):
        body = real(path)
        with open(path, "ab") as file:
            file.write(b"more")
        return body

    monkeypatch.setattr(Path, "read_bytes", read_and_grow)
    with pytest.raises(BodyChanged):
        lazy.read("1.txt")


@pytest.mark.parametrize("name", ["", "other.dat", "../0.txt", "nothing.txt", "deep/leaf.txt"])
def test_only_indexed_names_are_read(folder, opened, name):
    lazy = LazyBodies(folder, "*.txt")
    assert name not in lazy
    for ask in (lazy.read, lazy.info):
        with pytest.raises(KeyError):
            ask(name)
    assert opened == []


def test_an_empty_folder_and_wrong_arguments(tmp_path):
    assert list(LazyBodies(tmp_path)) == []
    with pytest.raises(NotADirectoryError):
        LazyBodies(tmp_path / "missing")
    with pytest.raises(ValueError, match="max_cached_bytes"):
        LazyBodies(tmp_path, max_cached_bytes=-1)


def test_threads_get_the_right_bodies_and_the_count_stays_right(folder):
    lazy, workers = LazyBodies(folder, "*.txt", max_cached_bytes=250), 6
    together = threading.Barrier(workers, timeout=5)

    def work(seed):
        together.wait()
        return all(
            lazy.read(f"{(n * seed) % 5}.txt") == bytes([(n * seed) % 5]) * 100 for n in range(40)
        )

    with ThreadPoolExecutor(workers) as threads:
        assert all(threads.map(work, range(1, workers + 1), timeout=20))
    assert lazy.cached_bytes == sum(map(len, lazy._cache.values())) <= 250
