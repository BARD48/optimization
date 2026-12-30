import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from velopt.reliability.atomic_swap import NotVerified, build_and_swap, optimized, recover_swap
from velopt.reliability.atomic_swap.benchmark import SUITE

KINDS = pytest.mark.parametrize("kind", ["file", "folder"])


def builder(kind, text, tick=lambda: None):
    """Writes ``text`` three times, in one file or in three."""

    def build(path):
        if kind == "folder":
            path.mkdir()
        for number in range(3):
            tick()
            with open(path / str(number) if kind == "folder" else path, "a") as file:
                file.write(text)

    return build


def content(path):
    """The version that is there, ``None`` for nothing, or an error for anything in between."""
    if not path.exists():
        return None
    parts = [part.read_text() for part in path.iterdir()] if path.is_dir() else [path.read_text()]
    text = "".join(parts)
    assert len(parts) in (1, 3) and len(text) == 9 and len(set(text)) == 1, text
    return text[:3]


@KINDS
def test_the_new_version_takes_the_place_of_the_old_and_nothing_is_left(tmp_path, kind):
    target = tmp_path / "thing"
    for text in ("aaa", "bbb", "ccc"):
        build_and_swap(str(target), builder(kind, text))
        assert content(target) == text
        assert os.listdir(tmp_path) == ["thing"]


@KINDS
def test_a_failing_or_refused_build_changes_nothing(tmp_path, kind):
    target = tmp_path / "thing"
    build_and_swap(target, builder(kind, "aaa"))
    seen = []

    def half(path):
        builder(kind, "bbb")(path)
        raise ConnectionError

    def verify(path):
        seen.append(content(path))
        return False

    with pytest.raises(ConnectionError):
        build_and_swap(target, half)
    with pytest.raises(NotVerified):
        build_and_swap(target, builder(kind, "bbb"), verify)
    with pytest.raises(ZeroDivisionError):
        build_and_swap(target, builder(kind, "bbb"), lambda path: 1 / 0)
    with pytest.raises(FileNotFoundError, match="made nothing"):
        build_and_swap(target, lambda path: None)
    with pytest.raises(ValueError, match="from a file to a folder"):
        build_and_swap(target, builder("file" if kind == "folder" else "folder", "bbb"))
    assert seen == ["bbb"]
    assert content(target) == "aaa" and os.listdir(tmp_path) == ["thing"]


class Crash(BaseException):
    """The end of the process. After it, nothing works any more, not even cleaning up."""


class Steps:
    """Counts the steps that touch the disk and dies before a chosen one."""

    def __init__(self, monkeypatch, die_before=None):
        self.taken = []
        self.die_before = die_before
        for name in ("_move", "_delete", "_flush", "_flush_names"):
            monkeypatch.setattr(optimized, name, self.watched(name, getattr(optimized, name)))

    def __call__(self, name="write"):
        if self.die_before is not None and len(self.taken) >= self.die_before:
            raise Crash
        self.taken.append(name)

    def watched(self, name, function):
        def step(*arguments):
            self(name)
            return function(*arguments)

        return step


@KINDS
@pytest.mark.parametrize("existed", [True, False])
def test_a_crash_before_any_step_leaves_a_whole_version(tmp_path, kind, existed):
    def one_life(folder, die_before):
        folder.mkdir()
        target = folder / "thing"
        if existed:
            build_and_swap(target, builder(kind, "ooo"))
        with pytest.MonkeyPatch.context() as patch:
            steps = Steps(patch, die_before)
            try:
                build_and_swap(target, builder(kind, "nnn", steps))
            except Crash:
                pass
            else:
                return steps.taken, target
        return None, target

    all_steps, _ = one_life(tmp_path / "complete", None)
    assert {"write", "_move", "_flush", "_flush_names"} <= set(all_steps)
    found = []
    for number in range(len(all_steps)):
        ended, target = one_life(tmp_path / str(number), number)
        assert ended is None
        before = content(target)
        repaired = recover_swap(target)
        assert repaired == (before is None and kind == "folder" and content(target) is not None)
        found.append(content(target))
        # Whatever the crash left, the next build works and tidies up.
        build_and_swap(target, builder(kind, "zzz"), orphan_age=-1)
        assert content(target) == "zzz" and os.listdir(target.parent) == ["thing"]
    old = "ooo" if existed else None
    assert set(found) == {old, "nnn"}
    assert found == sorted(found, key=lambda text: text == "nnn")  # once new, always new


def test_a_process_killed_between_the_two_renames(tmp_path):
    target = tmp_path / "thing"
    build_and_swap(target, builder("folder", "aaa"))
    code = (
        "import os, sys\n"
        "from pathlib import Path\n"
        "from velopt.reliability.atomic_swap import build_and_swap, optimized\n"
        "real = optimized._move\n"
        "def move(source, destination):\n"
        "    real(source, destination)\n"
        "    os._exit(7)\n"
        "optimized._move = move\n"
        "def build(path):\n"
        "    path.mkdir()\n"
        "    [(path / str(n)).write_text('bbb') for n in range(3)]\n"
        "build_and_swap(sys.argv[1], build)\n"
    )
    done = subprocess.run([sys.executable, "-c", code, str(target)], timeout=20, check=False)
    assert done.returncode == 7 and not target.exists()
    assert recover_swap(target) and content(target) == "bbb"
    assert not recover_swap(target)
    assert os.listdir(tmp_path) == ["thing"]


def test_a_failing_second_rename_is_undone(tmp_path, monkeypatch):
    target = tmp_path / "thing"
    build_and_swap(target, builder("folder", "aaa"))
    move = optimized._move

    def refuse_new(source, destination):
        if source.suffix == ".new":
            raise PermissionError("in use")
        move(source, destination)

    monkeypatch.setattr(optimized, "_move", refuse_new)
    with pytest.raises(PermissionError):
        build_and_swap(target, builder("folder", "bbb"))
    assert content(target) == "aaa" and os.listdir(tmp_path) == ["thing"]


def test_only_old_left_overs_with_the_exact_form_are_deleted(tmp_path):
    target, token = tmp_path / "data.db", "0123456789abcdef" * 2
    foreign = [
        ".data.db.new",
        f".data.db.{token}",
        f".data.db.{token}.new.txt",
        f".data.db.{token[:-1]}.new",
        f".data.db.{token.upper()}x.old",
        f"data.db.{token}.new",
        f".other.db.{token}.new",
        f".dataxdb.{token}.new",
    ]
    recent = f".data.db.{token[::-1]}.new"
    for name in (*foreign, recent, f".data.db.{token}.new", f".data.db.{token}.old"):
        (tmp_path / name).write_text("x")
        if name != recent:
            os.utime(tmp_path / name, (1, 1))
    build_and_swap(target, builder("file", "aaa"))
    assert sorted(os.listdir(tmp_path)) == sorted([*foreign, recent, "data.db"])


def test_a_missing_target_is_not_taken_from_a_lonely_left_over(tmp_path):
    """Somebody deleted the folder on purpose; an orphan of long ago must not bring it back."""
    orphan = tmp_path / f".thing.{'0' * 32}.old"
    orphan.mkdir()
    assert not recover_swap(tmp_path / "thing")
    assert not recover_swap(tmp_path / "no such folder" / "thing")
    assert orphan.exists() and not (tmp_path / "thing").exists()


def test_a_link_goes_on_pointing_to_the_replaced_file(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    build_and_swap(real / "thing", builder("file", "aaa"))
    try:
        link.symlink_to(real / "thing")
    except OSError:
        pytest.skip("this account may not make links")
    build_and_swap(link, builder("file", "bbb"))
    assert link.is_symlink() and content(real / "thing") == "bbb"
    assert os.listdir(real) == ["thing"]


@pytest.mark.skipif(os.name == "nt", reason="Windows has other permissions")
def test_permissions_are_kept(tmp_path):
    target = tmp_path / "secret"
    build_and_swap(target, builder("file", "aaa"))
    target.chmod(0o600)
    build_and_swap(target, builder("file", "bbb"))
    assert target.stat().st_mode & 0o777 == 0o600


def test_a_reader_of_a_file_never_sees_a_part(tmp_path):
    target, stop, errors, seen = tmp_path / "thing", threading.Event(), [], set()
    build_and_swap(target, builder("file", "aaa"))

    def read():
        while not stop.is_set():
            time.sleep(0.0005)
            try:
                seen.add(content(target))
            except PermissionError:
                continue  # Windows, in the very moment of the rename
            except BaseException as error:
                errors.append(error)
                return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        for number in range(20):
            build_and_swap(target, builder("file", "abc"[number % 3] * 3))
    finally:
        stop.set()
        reader.join(5)
    assert not reader.is_alive() and errors == []
    assert seen <= {"aaa", "bbb", "ccc"} and seen


def test_windows_is_asked_again_while_a_file_is_in_use(monkeypatch):
    calls, pauses = [], []

    def busy_twice(source, destination):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("in use")

    monkeypatch.setattr(optimized, "os", SimpleNamespace(name="nt", replace=busy_twice))
    monkeypatch.setattr(optimized, "time", SimpleNamespace(sleep=pauses.append))
    optimized._move("a", "b")
    assert len(calls) == 3 and len(pauses) == 2


def test_a_file_that_stays_in_use_is_given_up_after_about_a_second(monkeypatch):
    def busy(source, destination):
        raise PermissionError("in use")

    pauses = []
    monkeypatch.setattr(optimized, "os", SimpleNamespace(name="nt", replace=busy))
    monkeypatch.setattr(optimized, "time", SimpleNamespace(sleep=pauses.append))
    with pytest.raises(PermissionError):
        optimized._move("a", "b")
    assert 0.9 < sum(pauses) < 1.1


def test_the_benchmark_shows_what_a_failed_rebuild_leaves():
    in_place, swap = (variant.run(6) for variant in SUITE.variants)
    assert SUITE.equivalent(in_place, swap)
    assert SUITE.observe(in_place)["good_files_after_a_failed_rebuild"] == 0
    assert SUITE.observe(swap)["good_files_after_a_failed_rebuild"] == 6
