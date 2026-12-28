import os
import threading
from pathlib import Path

import pytest

from velopt.caching.file_identity import FileKeepsChanging, cached_by_file


@pytest.fixture
def file(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("one")
    return path


class Parser:
    """Returns the text in a new list, so that identity tells whether it was parsed again."""

    def __init__(self):
        self.calls = 0
        self.during = []  # actions, one per call, that happen after the text was read

    def __call__(self, path):
        self.calls += 1
        text = Path(path).read_text()
        if self.during:
            self.during.pop(0)()
        return [text]


def replace(path, text, like=None, second=None):
    """Put a new file in the place of the old one, as a careful writer does."""
    beside = path.with_suffix(".new")
    beside.write_text(text)
    if like is not None:
        os.utime(beside, ns=(like.st_atime_ns, like.st_mtime_ns))
    if second is not None:
        os.utime(beside, (second, second))
    os.replace(beside, path)


def test_parsed_once_while_nothing_changes(file):
    parse = Parser()
    load = cached_by_file(parse)
    first = load(file)
    assert first == ["one"]
    assert load(str(file)) is load(file) is first and parse.calls == 1


def test_a_replacement_of_equal_size_and_time_is_noticed(file):
    parse = Parser()
    load = cached_by_file(parse)
    load(file)
    before = file.stat()
    replace(file, "two", like=before)
    after = file.stat()
    assert (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns)
    assert load(file) == ["two"] and parse.calls == 2 and len(load) == 1


def test_changes_in_place_are_noticed_by_size_or_time(file):
    load = cached_by_file(Parser())
    load(file)
    facts = file.stat()
    file.write_text("longer")
    os.utime(file, ns=(facts.st_atime_ns, facts.st_mtime_ns))
    assert load(file) == ["longer"]
    file.write_text("LONGER")
    os.utime(file, ns=(facts.st_atime_ns, facts.st_mtime_ns + 1_000_000_000))
    assert load(file) == ["LONGER"]


def test_a_change_while_parsing_leads_to_another_attempt(file):
    parse = Parser()
    parse.during = [lambda: replace(file, "two"), lambda: None]
    load = cached_by_file(parse)
    assert load(file) == ["two"] and parse.calls == 2
    assert load(file) == ["two"] and parse.calls == 2


def test_an_error_caused_by_a_change_is_not_reported(file):
    def nonsense():
        replace(file, "two")
        raise ValueError("half old, half new")

    parse = Parser()
    parse.during = [nonsense]
    assert cached_by_file(parse)(file) == ["two"]


def test_a_file_that_never_stands_still(file):
    parse = Parser()
    parse.during = [lambda n=n: replace(file, "x" * n) for n in range(10)]
    load = cached_by_file(parse, attempts=4)
    with pytest.raises(FileKeepsChanging, match="4 attempts"):
        load(file)
    assert parse.calls == 4 and len(load) == 0
    parse.during = []
    assert load(file) == ["xxx"]


def test_a_broken_file_is_reported_each_time_and_can_be_repaired(file):
    calls = []

    def parse(path):
        calls.append(path)
        return int(Path(path).read_text())

    load = cached_by_file(parse)
    for _ in range(2):
        with pytest.raises(ValueError, match="invalid literal"):
            load(file)
    assert len(calls) == 2  # not remembered, and not tried several times per call either
    replace(file, "7")
    assert load(file) == 7


def test_a_missing_file_is_not_remembered(tmp_path):
    parse = Parser()
    load = cached_by_file(parse)
    path = tmp_path / "later.txt"
    for _ in range(2):
        with pytest.raises(FileNotFoundError):
            load(path)
    path.write_text("here")
    assert load(path) == ["here"]
    path.unlink()
    with pytest.raises(FileNotFoundError):
        load(path)
    path.write_text("here")
    assert load(path) == ["here"]


def test_a_file_that_is_deleted_while_it_is_parsed(file):
    parse = Parser()
    parse.during = [file.unlink]
    with pytest.raises(FileNotFoundError):
        cached_by_file(parse)(file)


def test_a_link_that_is_moved_is_noticed(tmp_path, file):
    other = tmp_path / "other.txt"
    other.write_text("two")
    os.utime(other, ns=(file.stat().st_atime_ns, file.stat().st_mtime_ns))
    pointer = tmp_path / "current"
    try:
        os.symlink(file, pointer)
    except OSError:
        pytest.skip("this system does not let us create symbolic links")
    load = cached_by_file(Parser())
    assert load(pointer) == ["one"]
    pointer.unlink()
    os.symlink(other, pointer)
    assert load(pointer) == ["two"]


def test_a_relative_path_follows_the_current_folder(tmp_path, monkeypatch):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "f.txt").write_text(name)
    load = cached_by_file(Parser())
    for name in ("a", "b", "a"):
        monkeypatch.chdir(tmp_path / name)
        assert load("f.txt") == [name]


def test_the_least_recently_used_file_goes_and_forget(tmp_path):
    parse = Parser()
    load = cached_by_file(parse, max_entries=2)
    paths = [tmp_path / name for name in "abc"]
    for path in paths:
        path.write_text(path.name)
    load(paths[0])
    load(paths[1])
    load(paths[0])
    load(paths[2])
    assert len(load) == 2 and parse.calls == 3
    load(paths[0])
    assert parse.calls == 3
    load.forget(paths[0])
    load.forget(tmp_path / "never seen")
    load(paths[0])
    assert parse.calls == 4
    load.forget()
    assert len(load) == 0


def test_none_is_a_result_and_the_name_is_kept(file):
    calls = []

    @cached_by_file
    def check(path):
        """Look at it."""
        calls.append(path)

    assert check(file) is None and check(file) is None and len(calls) == 1
    assert check.__name__ == "check" and check.__doc__ == "Look at it."


@pytest.mark.parametrize("options", [{"max_entries": 0}, {"attempts": 0}])
def test_wrong_limits_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        cached_by_file(Parser(), **options)


def test_readers_never_go_back_to_an_older_version(file):
    replace(file, "0")
    load = cached_by_file(lambda path: int(Path(path).read_text()), attempts=50)
    done, wrong = threading.Event(), []

    def read():
        last = 0
        while not done.is_set():
            try:
                value = load(file)
            except PermissionError:  # Windows, while the file is being replaced
                continue
            if value < last:
                wrong.append((last, value))
            last = value

    threads = [threading.Thread(target=read, daemon=True) for _ in range(3)]
    for thread in threads:
        thread.start()
    for version in range(1, 60):
        try:
            # Times of their own, because a file system may use the number of a deleted file again.
            replace(file, str(version), second=1_000_000 + version)
        except PermissionError:  # Windows, while somebody reads it
            continue
    done.set()
    for thread in threads:
        thread.join(5)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []
    assert load(file) == int(file.read_text())
