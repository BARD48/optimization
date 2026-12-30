import errno
import os
import random
import threading
import time

import pytest

from velopt.reliability.bounded_quarantine import Quarantine
from velopt.reliability.bounded_quarantine.benchmark import SUITE


class Clock:
    def __init__(self):
        self.now = time.time()

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make(tmp_path, clock):
    def build(**limits):
        return Quarantine(tmp_path / "failed", clock=clock, **limits)

    return build


@pytest.fixture
def output(tmp_path):
    def write(name="out.txt", content=b"evidence"):
        path = tmp_path / name
        path.write_bytes(content)
        return path

    return write


def contents(quarantine):
    return [path.read_bytes() for path in quarantine.kept()]


def test_a_failed_file_moves_in_with_its_name_and_content(make, output):
    quarantine, file = make(), output("report v1.pdf", b"broken")
    target = quarantine.keep(str(file))
    assert not file.exists() and target.parent == quarantine.folder
    assert target.name.endswith("-report v1.pdf") and target.read_bytes() == b"broken"
    assert quarantine.kept() == [target]


def test_the_number_is_bounded_and_the_oldest_go_first(make, output):
    quarantine = make(max_files=3)
    for number in range(10):  # all within one tick of the clock, and all just written
        quarantine.keep(output(content=b"%d" % number))
        assert len(os.listdir(quarantine.folder)) <= 3
    assert contents(quarantine) == [b"7", b"8", b"9"]


def test_the_bytes_are_bounded_at_every_moment(make, output, monkeypatch):
    quarantine, pick, seen = make(max_bytes=1000, max_files=50), random.Random(1), []
    rename = os.rename

    def watched(source, target):
        rename(source, target)
        seen.append(sum(entry.stat().st_size for entry in os.scandir(quarantine.folder)))

    monkeypatch.setattr(os, "rename", watched)
    sizes = [pick.randint(0, 500) for _ in range(40)]
    for size in sizes:
        file, end = output(content=b"x" * size), time.monotonic() + 10
        # On Windows a virus scanner may have the last files open for a moment.
        while (kept := quarantine.keep(file)) is None and time.monotonic() < end:
            time.sleep(0.01)
        assert kept is not None
    assert max(seen) <= 1000
    left = [len(content) for content in contents(quarantine)]
    assert left == sizes[-len(left) :] and sum(left) + sizes[-len(left) - 1] > 500


def test_old_files_are_deleted(make, output, clock):
    quarantine = make(max_age=100)
    quarantine.keep(output(content=b"old"))
    clock.now += 60
    quarantine.keep(output(content=b"newer"))
    clock.now += 40
    assert quarantine.prune() == 0
    clock.now += 1
    assert quarantine.prune() == 1 and contents(quarantine) == [b"newer"]


def test_a_file_that_can_never_fit_is_left_where_it_is(make, output):
    quarantine = make(max_bytes=10)
    quarantine.keep(output(content=b"small"))
    large = output("large", b"x" * 11)
    assert quarantine.keep(large) is None and large.exists()
    assert contents(quarantine) == [b"small"]  # nothing was deleted in vain


def test_a_crash_in_the_middle_leaves_the_limit_intact(make, output, clock, monkeypatch):
    quarantine = make(max_files=2)
    for content in (b"a", b"b"):
        quarantine.keep(output(content=content))

    def dies(source, target):
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "rename", dies)
    file = output(content=b"c")
    with pytest.raises(KeyboardInterrupt):
        quarantine.keep(file)
    monkeypatch.undo()
    assert len(os.listdir(quarantine.folder)) <= 2 and file.exists()
    # A new process with stricter limits applies them to what it finds.
    assert make(max_files=1).keep(file) is not None
    assert contents(make(max_files=1)) == [b"c"]


def _set_time(path, moment):
    os.utime(path, (moment, moment))


def test_what_somebody_is_writing_is_counted_but_not_deleted(make, output, clock):
    quarantine = make(max_files=2, settle=60)
    target = quarantine.keep(output(content=b"still open"))
    foreign = quarantine.folder / "dump.txt"
    foreign.write_bytes(b"half")
    clock.now += 100
    _set_time(target, clock.now - 5)  # changed long after its arrival
    _set_time(foreign, clock.now - 5)
    file = output(content=b"new")
    assert quarantine.keep(file) is None and file.exists()  # both places are taken
    assert target.exists() and foreign.exists()
    clock.now += 60  # neither was changed again
    assert quarantine.keep(file) is not None
    assert target.exists() is False and foreign.exists()  # the older arrival went
    assert quarantine.keep(output(content=b"newest")) is not None
    assert contents(quarantine) == [b"new", b"newest"]


def test_a_time_in_the_far_future_does_not_protect_a_file(make, clock):
    quarantine = make(max_files=1)
    for name in ("a", "b"):
        (quarantine.folder / name).write_bytes(b"")
        _set_time(quarantine.folder / name, clock.now + 1e6)
    assert quarantine.prune() == 1


def test_names_never_collide(make, output):
    quarantine = make(max_files=200)
    targets = [quarantine.keep(output(content=b"%d" % n)) for n in range(40)]
    assert len(set(targets)) == 40
    assert contents(quarantine) == [b"%d" % n for n in range(40)]


def test_a_long_name_keeps_its_ending(make, output):
    file = output("ü" * 100 + ".json")
    target = make().keep(file)
    assert target.name.endswith("ü.json") and len(os.fsencode(target.name)) <= 255


@pytest.fixture
def other_file_system(monkeypatch):
    def refuse(source, target):
        raise OSError(errno.EXDEV, "another file system")

    monkeypatch.setattr(os, "rename", refuse)


def test_a_move_across_file_systems(make, output, clock, other_file_system):
    quarantine, file = make(max_files=2), output(content=b"x" * 200_000)
    _set_time(file, 1_000_000)
    target = quarantine.keep(file)
    assert target.read_bytes() == b"x" * 200_000 and not file.exists()
    assert target.stat().st_mtime == 1_000_000
    assert os.listdir(quarantine.folder) == [target.name]
    for number in range(3):
        quarantine.keep(output(content=b"%d" % number))
    assert contents(quarantine) == [b"1", b"2"]


def test_a_copy_that_fails_keeps_the_source_and_leaves_nothing(
    make, output, other_file_system, monkeypatch
):
    quarantine, file = make(), output()

    def full(descriptor):
        raise OSError(errno.ENOSPC, "no space")

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(OSError, match="no space"):
        quarantine.keep(file)
    assert file.read_bytes() == b"evidence" and os.listdir(quarantine.folder) == []


def test_the_leftover_of_a_killed_copy_goes_once_nobody_writes_it(make, clock):
    quarantine = make(settle=60)
    left = quarantine.folder / "partial-00001700000000000000-00000000-x"
    left.write_bytes(b"half")
    _set_time(left, clock.now - 59)
    assert quarantine.prune() == 0 and quarantine.kept() == []  # not shown as evidence
    clock.now += 2
    assert quarantine.prune() == 1 and not left.exists()


def _link(link, target, folder=False):
    try:
        os.symlink(target, link, target_is_directory=folder)
    except (OSError, NotImplementedError):
        pytest.skip("links cannot be made here")


def test_links_are_not_followed(make, output, clock, tmp_path):
    outside = output("outside.txt", b"precious")
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    (folder / "inside.txt").write_bytes(b"precious")
    quarantine = make(max_files=1)
    _link(tmp_path / "link", outside)
    with pytest.raises(ValueError, match="regular"):
        quarantine.keep(tmp_path / "link")
    _link(quarantine.folder / "to-file", outside)
    _link(quarantine.folder / "to-folder", folder, folder=True)
    clock.now += 1e6
    assert quarantine.prune() == 2 and os.listdir(quarantine.folder) == []
    assert outside.read_bytes() == b"precious" and (folder / "inside.txt").exists()


def test_only_regular_files_are_taken_and_folders_are_left_alone(make, clock, tmp_path):
    quarantine = make(max_files=1)
    with pytest.raises(ValueError, match="regular"):
        quarantine.keep(tmp_path)
    with pytest.raises(FileNotFoundError):
        quarantine.keep(tmp_path / "missing")
    (quarantine.folder / "sub").mkdir()
    (quarantine.folder / "sub" / "file").write_bytes(b"")
    clock.now += 1e9
    assert quarantine.prune() == 0 and (quarantine.folder / "sub" / "file").exists()


def test_a_file_that_cannot_be_deleted_does_not_stop_the_rest(make, output, monkeypatch, clock):
    quarantine = make(max_age=100)
    first, second = (quarantine.keep(output(content=name)) for name in (b"a", b"b"))
    unlink = os.unlink

    def guarded(path, **options):
        if os.fspath(path) == os.fspath(first):
            raise PermissionError("in use")
        unlink(path, **options)

    monkeypatch.setattr(os, "unlink", guarded)
    clock.now += 200
    assert quarantine.prune() == 1 and first.exists() and not second.exists()


def test_threads_share_one_quarantine(make, tmp_path):
    quarantine, errors = make(max_files=5), []
    barrier = threading.Barrier(4, timeout=5)

    def work(name):
        try:
            barrier.wait()
            for number in range(10):
                file = tmp_path / f"{name}-{number}"
                file.write_bytes(b"x")
                assert quarantine.keep(file) is not None
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(n,), daemon=True) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert errors == [] and len(quarantine.kept()) == 5


@pytest.mark.parametrize(
    "limits", [{"max_files": 0}, {"max_bytes": 0}, {"max_age": 0}, {"settle": -1}]
)
def test_wrong_limits_are_refused(make, limits):
    with pytest.raises(ValueError, match="limits"):
        make(**limits)


def test_the_benchmark_shows_a_bounded_folder():
    outputs = SUITE.datasets["small"]()
    expected, result = (variant.run(outputs) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result) and len(result.latest) == 3
    assert expected.files == len(outputs) and result.files <= 8 and result.size <= 100_000
