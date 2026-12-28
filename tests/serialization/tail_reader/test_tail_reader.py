import random

import pytest

from velopt.serialization.tail_reader import TailBuffer, TailTooShort
from velopt.serialization.tail_reader.baseline import WholeStream


def fed(size, chunks):
    tail = TailBuffer(size)
    for chunk in chunks:
        tail.feed(chunk)
    return tail


def test_a_border_between_chunks_can_be_anywhere():
    stream = b"a: 1\nb: 22\nb: 333\n"
    for size in range(1, len(stream) + 3):
        for first in range(len(stream) + 1):
            for second in range(first, len(stream) + 1):
                tail = fed(size, [stream[:first], stream[first:second], stream[second:]])
                assert tail.tail == stream[-size:]
                assert tail.total == len(stream) and tail.complete == (size >= len(stream))


def test_an_answer_is_the_answer_of_the_whole_stream():
    pick = random.Random(1)
    known = unknown = absent = 0
    for _ in range(3000):
        whole, tail = WholeStream(), TailBuffer(pick.randint(1, 30))
        for _ in range(pick.randrange(12)):
            chunk = bytes(pick.choices(b"ab:", k=pick.choice((0, 1, 2, 5, 40))))
            whole.feed(chunk)
            tail.feed(chunk)
        marker = bytes(pick.choices(b"ab:", k=pick.randint(1, 5)))
        expected = whole.after_last(marker)
        try:
            answer = tail.after_last(marker)
        except TailTooShort:
            assert not tail.complete
            unknown += 1
            continue
        assert answer == expected
        known += 1
        absent += answer is None
    assert min(known, unknown, absent) > 100


def test_a_trailer_longer_than_the_tail_is_unknown():
    stream = b"head usage=" + b"9" * 20
    assert fed(26, [stream]).after_last(b"usage=") == b"9" * 20
    for size in (25, 20, 1):  # the marker is cut in two, just outside, far outside
        with pytest.raises(TailTooShort, match="not in the last"):
            fed(size, [stream]).after_last(b"usage=")


def test_a_missing_marker_is_certain_only_if_nothing_was_dropped():
    assert fed(4, [b"ab", b"cd"]).after_last(b"x") is None
    assert fed(4, []).after_last(b"x") is None
    with pytest.raises(TailTooShort):
        fed(4, [b"ab", b"cde"]).after_last(b"x")


def test_an_empty_trailer():
    assert fed(4, [b"abcd", b"x"]).after_last(b"x") == b""


def test_what_is_held_is_bounded():
    tail = TailBuffer(100)
    for length in [1] * 1000 + [99] * 50 + [100, 101, 10**6, 0, 3]:
        tail.feed(b"z" * length)
        assert len(tail._kept) <= 200
    assert tail.total == 1000 + 99 * 50 + 201 + 10**6 + 3 and tail.tail == b"z" * 100


def test_chunks_are_copied():
    chunk = bytearray(b"abcdef")
    tail = fed(4, [memoryview(chunk)])
    chunk[:] = b"------"
    tail.feed(memoryview(b"g"))
    assert tail.tail == b"defg"


def test_wrong_arguments():
    for size in (0, -1):
        with pytest.raises(ValueError, match="size"):
            TailBuffer(size)
    with pytest.raises(ValueError, match="marker"):
        TailBuffer(1).after_last(b"")
