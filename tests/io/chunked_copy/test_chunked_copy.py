import hashlib
import io
import random

import pytest

from velopt.io.chunked_copy import CopyResult, StreamTooLarge, baseline, copy_stream


class Source:
    """Gives as many bytes as it likes, and remembers what it was asked for."""

    def __init__(self, data, sizes=None, error=None):
        self.data, self.sizes, self.error = data, sizes, error
        self.given = 0
        self.largest = 0

    def read(self, size):
        self.largest = max(self.largest, size)
        if self.error and self.given >= len(self.data) // 2:
            raise self.error
        if self.sizes:
            size = min(size, self.sizes.randint(1, 50))
        piece = self.data[self.given : self.given + size]
        self.given += len(piece)
        return piece


@pytest.mark.parametrize("size", [0, 1, 99, 100, 101, 1000, 5000])
@pytest.mark.parametrize("block", [1, 100, 1 << 18])
def test_same_result_as_reading_it_whole(tmp_path, size, block):
    data = random.Random(size).randbytes(size)
    expected = baseline.copy_stream(io.BytesIO(data), tmp_path / "a", limit=size)
    assert copy_stream(io.BytesIO(data), tmp_path / "b", limit=size, block=block) == expected
    assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes() == data
    assert expected == CopyResult(size, hashlib.sha256(data).hexdigest())


@pytest.mark.parametrize("block", [1, 7, 100, 4096])
@pytest.mark.parametrize("limit", [0, 1, 100, 1000])
def test_the_limit_is_exact(tmp_path, limit, block):
    exact = Source(b"x" * limit)
    assert copy_stream(exact, tmp_path / "exact", limit=limit, block=block).size == limit
    longer = Source(b"x" * (limit + 10_000))
    with pytest.raises(StreamTooLarge) as caught:
        copy_stream(longer, tmp_path / "longer", limit=limit, block=block)
    assert caught.value.limit == limit
    assert longer.given == limit + 1
    assert [entry.name for entry in tmp_path.iterdir()] == ["exact"]


def test_short_reads_are_not_the_end(tmp_path):
    data = random.Random(1).randbytes(10_000)
    result = copy_stream(Source(data, random.Random(2)), tmp_path / "x", limit=20_000)
    assert result == CopyResult(len(data), hashlib.sha256(data).hexdigest())
    assert (tmp_path / "x").read_bytes() == data


def test_no_read_is_larger_than_a_block(tmp_path):
    source = Source(bytes(100_000))
    copy_stream(source, tmp_path / "x", limit=1 << 40, block=4096)
    assert source.largest == 4096


@pytest.mark.parametrize("error", [OSError("gone"), KeyboardInterrupt(), StreamTooLarge(1)])
def test_a_failure_leaves_the_old_target_and_nothing_else(tmp_path, error):
    target = tmp_path / "x"
    target.write_bytes(b"old")
    with pytest.raises(type(error)):
        copy_stream(Source(bytes(5000), error=error), target, limit=10_000, block=100)
    assert target.read_bytes() == b"old"
    assert list(tmp_path.iterdir()) == [target]
    copy_stream(Source(b"new"), target, limit=3)
    assert target.read_bytes() == b"new"


def test_a_source_without_data_yet_is_not_an_empty_one(tmp_path):
    class NotYet:
        def read(self, size):
            return None

    with pytest.raises(BlockingIOError):
        copy_stream(NotYet(), tmp_path / "x", limit=10)
    assert not list(tmp_path.iterdir())


def test_other_algorithms_and_wrong_arguments(tmp_path):
    result = copy_stream(io.BytesIO(b"abc"), tmp_path / "x", limit=3, algorithm="blake2b")
    assert result.digest == hashlib.blake2b(b"abc").hexdigest()
    for options in ({"limit": -1}, {"limit": 1, "block": 0}, {"limit": 1, "algorithm": "none"}):
        with pytest.raises(ValueError):
            copy_stream(io.BytesIO(b"abc"), tmp_path / "y", **options)
    with pytest.raises(FileNotFoundError):
        copy_stream(io.BytesIO(b"abc"), tmp_path / "missing" / "y", limit=9)
    assert [entry.name for entry in tmp_path.iterdir()] == ["x"]
