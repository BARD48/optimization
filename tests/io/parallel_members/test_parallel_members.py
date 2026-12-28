import io
import os
import random
import shutil
import struct
import subprocess
import threading
import zipfile
import zlib

import pytest

from velopt.io.parallel_members import (
    ArchiveCancelled,
    ArchiveTooLarge,
    baseline,
    optimized,
    write_archive,
)

FACTS = ["filename", "date_time", "compress_type", "CRC", "file_size", "compress_size", "flag_bits"]


def walk(data):
    """Read an archive front to back by its local headers, as a reader without a directory does."""
    at, found = 0, []
    while data[at : at + 4] == b"PK\x03\x04":
        (_, flags, method, _, _, crc, packed, size, name, extra) = struct.unpack(
            "<5H3L2H", data[at + 4 : at + 30]
        )
        assert method == 8 and extra == 0
        title = data[at + 30 : at + 30 + name].decode("utf-8" if flags & 0x800 else "ascii")
        body = zlib.decompress(data[at + 30 + name : at + 30 + name + packed], -15)
        assert len(body) == size and zlib.crc32(body) == crc
        found.append((title, body))
        at += 30 + name + packed
    assert data[at : at + 4] in (b"PK\x01\x02", b"PK\x05\x06")
    return found


def described(path):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        return [
            {key: getattr(m, key) for key in FACTS} | {"mode": m.external_attr >> 16}
            for m in archive.infolist()
        ]


def make(seed, count=12):
    pick = random.Random(seed)
    members = [("empty.txt", b""), ("one", b"x"), ("ü/日本.txt", "ç".encode() * 1000)]
    for number in range(count):
        size = pick.choice([10, 5000, 300_000])
        noise = pick.randbytes(size // 10)
        members.append((f"d{number % 3}/{number}.bin", noise + b"text " * (size // 5)))
    pick.shuffle(members)
    return members


@pytest.mark.parametrize("workers", [1, 2, 5, None])
def test_the_archive_is_that_of_the_library(tmp_path, workers):
    members = make(workers or 9)
    write_archive(tmp_path / "ours.zip", iter(members), workers=workers, buffer=1000)
    baseline.write_archive(tmp_path / "theirs.zip", iter(members))
    assert described(tmp_path / "ours.zip") == described(tmp_path / "theirs.zip")
    assert walk((tmp_path / "ours.zip").read_bytes()) == members
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ours.zip", "theirs.zip"]


def test_files_keep_their_time_and_mode(tmp_path):
    for number, moment in enumerate([1_700_000_001, 1_000_000_000]):
        path = tmp_path / f"{number}.txt"
        path.write_bytes(b"content" * 1000 * number)
        os.utime(path, (moment, moment))
    members = [(f"in/{n}.txt", tmp_path / f"{n}.txt") for n in range(2)]
    members.append(("in/as text.txt", str(tmp_path / "1.txt")))
    write_archive(tmp_path / "ours.zip", members)
    baseline.write_archive(tmp_path / "theirs.zip", members)
    assert described(tmp_path / "ours.zip") == described(tmp_path / "theirs.zip")


def test_a_time_the_format_cannot_hold_is_moved_to_its_edge(tmp_path):
    path = tmp_path / "old.txt"
    path.write_bytes(b"x")
    os.utime(path, (100_000, 100_000))
    write_archive(tmp_path / "a.zip", [("old.txt", path)])
    assert described(tmp_path / "a.zip")[0]["date_time"] == (1980, 1, 1, 0, 0, 0)


@pytest.mark.skipif(not shutil.which("unzip"), reason="there is no unzip here")
def test_another_program_accepts_it(tmp_path):
    write_archive(tmp_path / "a.zip", [(n, d) for n, d in make(3) if n.isascii()])
    done = subprocess.run(["unzip", "-tq", "a.zip"], cwd=tmp_path, capture_output=True, timeout=30)
    assert done.returncode == 0, done.stdout


def test_no_members_make_an_empty_archive(tmp_path):
    write_archive(tmp_path / "a.zip", [])
    assert described(tmp_path / "a.zip") == []


def test_workers_run_side_by_side_and_the_order_stays(tmp_path, monkeypatch):
    """Each of the first two members waits until the other one is being compressed too."""
    barrier, real = threading.Barrier(2), optimized._pack
    first = {b"0" * 10, b"1" * 10}

    def pack(source, *rest):
        if source in first:
            barrier.wait(10)
        return real(source, *rest)

    monkeypatch.setattr(optimized, "_pack", pack)
    members = [(str(n), str(n).encode() * 10) for n in range(6)]
    write_archive(tmp_path / "a.zip", members, workers=2)
    assert walk((tmp_path / "a.zip").read_bytes()) == members


def test_only_a_few_members_are_taken_ahead(tmp_path, monkeypatch):
    taken, written, ahead = [], [], []
    real = optimized._Container.add

    def add(self, name, packed):
        real(self, name, packed)
        written.append(name)

    monkeypatch.setattr(optimized._Container, "add", add)

    def members():
        for number in range(40):
            taken.append(number)
            ahead.append(len(taken) - len(written))
            yield str(number), bytes(1000)

    write_archive(tmp_path / "a.zip", members(), workers=3)
    assert len(written) == 40 and max(ahead) <= 2 * 3


def test_large_members_go_to_work_files_and_small_ones_do_not(tmp_path, monkeypatch):
    bodies = []
    real = optimized._Container.add

    def add(self, name, packed):
        bodies.append((name, packed.body._rolled))
        real(self, name, packed)

    monkeypatch.setattr(optimized._Container, "add", add)
    noise = random.Random(1).randbytes(50_000)
    write_archive(tmp_path / "a.zip", [("small", noise[:100]), ("large", noise)], buffer=10_000)
    assert bodies == [("small", False), ("large", True)]


def nothing_left(tmp_path, before):
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    assert not [t for t in threading.enumerate() if t.name.startswith("write-archive")]


def test_a_member_that_cannot_be_read_leaves_nothing_behind(tmp_path):
    (tmp_path / "a.zip").write_bytes(b"the old one")
    noise = random.Random(1).randbytes(200_000)
    members = [("1", noise), ("2", noise), ("3", tmp_path / "missing"), ("4", noise)]
    with pytest.raises(FileNotFoundError):
        write_archive(tmp_path / "a.zip", members, workers=4, buffer=100)
    assert (tmp_path / "a.zip").read_bytes() == b"the old one"
    nothing_left(tmp_path, ["a.zip"])


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_an_error_of_the_generator_leaves_nothing_behind(tmp_path, error):
    def members():
        for number in range(5):
            yield str(number), random.Random(number).randbytes(100_000)
        raise error("stop here")

    with pytest.raises(error, match="stop here"):
        write_archive(tmp_path / "a.zip", members(), workers=2, buffer=100)
    nothing_left(tmp_path, [])


def test_another_thread_can_stop_it(tmp_path):
    stop, noise = threading.Event(), random.Random(1).randbytes(100_000)

    def members():
        for number in range(1_000_000):
            if number == 7:
                stop.set()
            yield str(number), noise

    with pytest.raises(ArchiveCancelled):
        write_archive(tmp_path / "a.zip", members(), workers=2, buffer=100, stop=stop)
    nothing_left(tmp_path, [])


def test_a_stop_after_the_last_member_still_counts(tmp_path):
    stop = threading.Event()

    def members():
        yield "a", b""
        stop.set()

    with pytest.raises(ArchiveCancelled):
        write_archive(tmp_path / "a.zip", members(), stop=stop)
    nothing_left(tmp_path, [])


def test_a_failed_replace_leaves_nothing_behind(tmp_path):
    (tmp_path / "a.zip").mkdir()
    with pytest.raises(OSError):
        write_archive(tmp_path / "a.zip", [("a", b"x")])
    nothing_left(tmp_path, ["a.zip"])


@pytest.mark.parametrize(
    "name", ["", "/a", "a/", "../a", "a/../b", "./a", "a//b", "a\\b", "C:a", "a\0", "x" * 70_000]
)
def test_names_that_could_do_harm_are_refused(tmp_path, name):
    with pytest.raises(ValueError, match="name"):
        write_archive(tmp_path / "a.zip", [("good", b""), (name, b"")])
    nothing_left(tmp_path, [])


def test_a_repeated_name_is_refused(tmp_path):
    with pytest.raises(ValueError, match="already"):
        write_archive(tmp_path / "a.zip", [("a", b"1"), ("a", b"2")])


@pytest.mark.parametrize("options", [{"workers": 0}, {"buffer": 0}, {"level": 10}])
def test_wrong_arguments_are_refused(tmp_path, options):
    with pytest.raises(ValueError, match="workers"):
        write_archive(tmp_path / "a.zip", [], **options)


def test_the_end_of_the_plain_format_is_an_error(tmp_path, monkeypatch):
    """The limits are made small, as nobody wants to wait for 4 GiB."""
    noise = random.Random(1).randbytes(600)
    monkeypatch.setattr(optimized, "_TOO_LARGE", 1000)
    write_archive(tmp_path / "fits.zip", [("a", noise)])
    with pytest.raises(ArchiveTooLarge, match="a member"):
        write_archive(tmp_path / "a.zip", [("a", bytes(1000))])
    with pytest.raises(ArchiveTooLarge, match="the archive"):
        write_archive(tmp_path / "a.zip", [("a", noise), ("b", noise)])
    with pytest.raises(ArchiveTooLarge, match="the archive"):  # only the directory is too much
        write_archive(tmp_path / "a.zip", [("a", noise), ("b" * 180, b"")])
    monkeypatch.setattr(optimized, "_TOO_MANY", 3)
    write_archive(tmp_path / "two.zip", [("a", b""), ("b", b"")])
    with pytest.raises(ArchiveTooLarge, match="too many"):
        write_archive(tmp_path / "a.zip", [("a", b""), ("b", b""), ("c", b"")])
    nothing_left(tmp_path, ["fits.zip", "two.zip"])


def test_two_archives_for_one_target_do_not_mix(tmp_path):
    barrier = threading.Barrier(2)

    def write(letter):
        barrier.wait(10)
        write_archive(tmp_path / "a.zip", [(f"{letter}{n}", letter.encode()) for n in range(20)])

    errors = []
    threads = [threading.Thread(target=write, args=(letter,)) for letter in "xy"]
    threading.excepthook, before = lambda info: errors.append(info.exc_value), threading.excepthook
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
            assert not thread.is_alive()
    finally:
        threading.excepthook = before
    assert all(isinstance(error, PermissionError) for error in errors)  # Windows, at the replace
    with zipfile.ZipFile(io.BytesIO((tmp_path / "a.zip").read_bytes())) as archive:
        assert len({name[0] for name in archive.namelist()}) == 1 and len(archive.namelist()) == 20
    nothing_left(tmp_path, ["a.zip"])
