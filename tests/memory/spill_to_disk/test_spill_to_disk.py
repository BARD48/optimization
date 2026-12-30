import csv
import gc
import io
import os
import random
import tempfile
import zipfile

import pytest

from velopt.memory.spill_to_disk import SpillBuffer, SpillLimit
from velopt.memory.spill_to_disk.baseline import collect


@pytest.fixture
def files(monkeypatch):
    """Every temporary file that is made, to count them and see them closed."""
    made, real = [], tempfile.TemporaryFile

    def counted(*args, **kwargs):
        made.append(real(*args, **kwargs))
        return made[-1]

    monkeypatch.setattr(tempfile, "TemporaryFile", counted)
    return made


@pytest.mark.parametrize("size", [0, 1, 99, 100, 101, 5000])
@pytest.mark.parametrize("step", [1, 7, 100, 10_000])
def test_the_content_is_the_same_on_both_sides_of_the_threshold(size, step, files, tmp_path):
    content = random.Random(size).randbytes(size)
    chunks = [content[start : start + step] for start in range(0, size, step)]
    with SpillBuffer(100, 10_000, folder=tmp_path) as body:
        assert [body.write(chunk) for chunk in chunks] == [len(chunk) for chunk in chunks]
        assert body.on_disk == (size > 100) and len(files) == (size > 100)
        assert body.tell() == size and body.read() == b""
        body.seek(0)
        assert body.read() == content == collect(chunks).read()
    assert body.closed and all(file.closed for file in files)
    assert os.listdir(tmp_path) == []


def test_memory_never_takes_more_than_the_threshold(files):
    with SpillBuffer(100) as body:
        body.write(b"a" * 60)
        memory = body._file
        body.write(b"b" * 1_000_000)
        assert memory.closed  # the large write never went there
        body.seek(0)
        assert body.read(61) == b"a" * 60 + b"b"


@pytest.mark.parametrize("seed", range(8))
def test_random_use_matches_a_file_in_memory(seed):
    pick, plain = random.Random(seed), io.BytesIO()
    with SpillBuffer(200, 5000) as body:
        for _ in range(150):
            action = pick.choice(("write", "read", "seek", "line", "into"))
            if action == "write":
                data = pick.choice((b"\n", b"ab\ncd", pick.randbytes(pick.randrange(60))))
                assert body.write(data) == plain.write(data)
            elif action == "read":
                size = pick.choice((-1, 0, 5, 50))
                assert body.read(size) == plain.read(size)
            elif action == "line":
                assert body.readline() == plain.readline()
            elif action == "into":
                ours, theirs = bytearray(20), bytearray(20)
                assert body.readinto(ours) == plain.readinto(theirs) and ours == theirs
            else:
                place = pick.randrange(len(plain.getvalue()) + 5)
                assert body.seek(place) == plain.seek(place)
            assert body.tell() == plain.tell()
        body.seek(0)
        assert body.read() == plain.getvalue()


@pytest.mark.parametrize("threshold", [10, 100])
def test_the_maximum_holds_in_memory_and_on_disk(threshold, files):
    with SpillBuffer(threshold, 100) as body:
        body.write(b"x" * 99)
        with pytest.raises(SpillLimit, match="101 bytes"):
            body.write(b"yy")
        assert body.write(b"z") == 1
        with pytest.raises(SpillLimit):
            body.write(b"!")
        body.seek(0)
        assert body.read() == b"x" * 99 + b"z"
        body.seek(50)
        body.write(b"-" * 50)  # overwriting does not make it larger
        body.seek(1000)
        with pytest.raises(SpillLimit):
            body.write(b"far away")
    assert all(file.closed for file in files)


def test_an_error_in_the_block_removes_the_file(files, tmp_path):
    with pytest.raises(KeyError), SpillBuffer(1, folder=tmp_path) as body:
        body.write(b"more than one byte")
        raise KeyError("the consumer failed")
    assert len(files) == 1 and files[0].closed and os.listdir(tmp_path) == []


def test_a_forgotten_buffer_removes_its_file_too(files):
    body = SpillBuffer(1)
    body.write(b"more than one byte")
    del body
    gc.collect()
    assert files[0].closed


def test_a_disk_that_is_full_while_moving_loses_nothing(monkeypatch):
    class Full(io.BytesIO):
        def write(self, data):
            raise OSError(28, "No space left on device")

    disk = Full()
    monkeypatch.setattr(tempfile, "TemporaryFile", lambda **_: disk)
    with SpillBuffer(5) as body:
        body.write(b"12345")
        with pytest.raises(OSError, match="No space"):
            body.write(b"6")
        assert disk.closed and not body.on_disk
        body.seek(0)
        assert body.read() == b"12345"


def test_after_closing_nothing_works_and_closing_again_does():
    body = SpillBuffer(1)
    body.write(b"abc")
    body.close()
    body.close()
    for use in (body.read, body.tell, lambda: body.write(b"x"), lambda: body.seek(0)):
        with pytest.raises(ValueError):
            use()


@pytest.mark.parametrize("threshold", [10, 1 << 20])
def test_the_standard_library_takes_it_for_a_file(threshold):
    with SpillBuffer(threshold) as body:
        with zipfile.ZipFile(body, "w") as archive:
            archive.writestr("a.txt", "hello " * 50)
        with zipfile.ZipFile(body) as archive:
            assert archive.read("a.txt") == b"hello " * 50
    with SpillBuffer(threshold) as body:
        body.write("naïve,1\nışık,2\n".encode())
        body.seek(0)
        text = io.TextIOWrapper(body, "utf-8", newline="")
        assert list(csv.reader(text)) == [["naïve", "1"], ["ışık", "2"]]
        text.detach()
        body.seek(0)
        assert len(list(body)) == 2


@pytest.mark.parametrize("limits", [(-1, 5), (6, 5)])
def test_limits_that_make_no_sense_are_refused(limits):
    with pytest.raises(ValueError, match="threshold"):
        SpillBuffer(*limits)


def test_other_buffers_are_counted_in_bytes():
    from array import array

    with SpillBuffer(4, 12) as body:
        numbers = array("I", [1, 2, 3])
        assert body.write(memoryview(numbers)) == 12
        body.seek(0)
        assert body.read() == numbers.tobytes()
