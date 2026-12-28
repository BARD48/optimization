import io
import random

import pytest

from velopt.io.replayable_body import BodyNotReplayable, ReplayableBody
from velopt.io.replayable_body.baseline import OneShotBody


class Source:
    """An iterator that can be closed, and that notes how much was taken from it."""

    def __init__(self, pieces, error=None):
        self.pieces, self.error = iter(pieces), error
        self.taken = self.closed = 0

    def __iter__(self):
        return self

    def __next__(self):
        piece = next(self.pieces, None)
        if piece is None:
            if self.error:
                raise self.error
            raise StopIteration
        self.taken += len(piece)
        return piece

    def close(self):
        self.closed += 1


@pytest.mark.parametrize("size", [1, 3, 1000])
@pytest.mark.parametrize("limit", [0, 1, 10, 1000])
def test_the_limit_is_exact(limit, size):
    for length, replayable in ((limit, True), (limit + 1, False)):
        data = random.Random(length).randbytes(length)
        body = ReplayableBody((data[at : at + size] for at in range(0, length, size)), limit=limit)
        assert body.replayable == replayable
        assert body.length == (length if replayable else None)
        assert b"".join(body) == data
        if replayable:
            assert b"".join(body) == data
        else:
            with pytest.raises(BodyNotReplayable):
                iter(body)


def test_equal_bytes_for_random_pieces():
    pick = random.Random(2)
    for _ in range(100):
        pieces = [pick.randbytes(pick.randint(0, 9)) for _ in range(pick.randint(0, 20))]
        body = ReplayableBody(iter(pieces), limit=50)
        assert b"".join(body) == b"".join(pieces)
        assert body.replayable == (sum(map(len, pieces)) <= 50)


def test_no_more_than_needed_is_read_ahead():
    source = Source([b"12345"] * 100)
    body = ReplayableBody(source, limit=10)
    assert source.taken == 15
    sending = iter(body)
    assert next(sending) == b"12345" and source.taken == 15
    assert [next(sending) for _ in range(3)] == [b"12345"] * 3 and source.taken == 20
    assert not body._held


def test_an_attempt_that_stopped_early():
    small = ReplayableBody([b"a", b"b", b"c"])
    assert next(iter(small)) == b"a"
    assert list(small) == [b"a", b"b", b"c"]
    large = ReplayableBody([b"a", b"b", b"c"], limit=1)
    assert next(iter(large)) == b"a"
    with pytest.raises(BodyNotReplayable):
        iter(large)


def test_two_readers_of_a_held_body_do_not_disturb_each_other():
    body = ReplayableBody([b"a", b"b"])
    one, two = iter(body), iter(body)
    assert [next(one), next(two), next(two), next(one)] == [b"a", b"a", b"b", b"b"]


def test_the_source_is_closed():
    held = Source([b"a"])
    body = ReplayableBody(held)
    assert held.closed and list(body) == [b"a"]
    sent = Source([b"aa"])
    for _ in ReplayableBody(sent, limit=1):
        assert not sent.closed
    assert sent.closed
    unused = Source([b"aa"])
    with ReplayableBody(unused, limit=1):
        assert not unused.closed
    assert unused.closed
    stopped = Source([b"aa", b"bb"])
    sending = iter(ReplayableBody(stopped, limit=1))
    next(sending)
    sending.close()
    assert stopped.closed


def test_errors_of_the_source():
    early = Source([b"a"], OSError("broken"))
    with pytest.raises(OSError):
        ReplayableBody(early)
    assert early.closed
    late = Source([b"a", b"b"], OSError("broken"))
    sending = iter(ReplayableBody(late, limit=1))
    assert [next(sending), next(sending)] == [b"a", b"b"]
    with pytest.raises(OSError):
        next(sending)
    assert late.closed


def test_files_are_read_in_blocks():
    data = random.Random(3).randbytes(200_000)
    file = io.BytesIO(data)
    body = ReplayableBody(file, limit=100_000)
    assert not body.replayable and file.tell() == 1 << 17
    pieces = list(body)
    assert b"".join(pieces) == data and max(map(len, pieces)) == 1 << 16
    assert file.closed

    class NotYet:
        def read(self, size):
            return None

    with pytest.raises(BlockingIOError):
        ReplayableBody(NotYet())


def test_a_reused_buffer_does_not_change_what_is_held():
    def reuse():
        buffer = bytearray(2)
        for number in range(3):
            buffer[:] = b"%02d" % number
            yield buffer

    assert list(ReplayableBody(reuse())) == [b"00", b"01", b"02"]


def test_the_usual_way_cannot_repeat():
    body = OneShotBody(iter([b"a"]))
    assert list(body) == [b"a"]
    with pytest.raises(BodyNotReplayable):
        iter(body)
    with pytest.raises(ValueError):
        ReplayableBody([], limit=-1)
