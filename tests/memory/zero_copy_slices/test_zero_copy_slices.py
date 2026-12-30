import random
from array import array

import pytest

from velopt.memory.zero_copy_slices import IncompleteFrame, baseline, iter_frames, iter_views


def frame(body, prefix=4):
    return len(body).to_bytes(prefix, "big") + body


def bodies(seed, count=30):
    pick = random.Random(seed)
    return [pick.randbytes(pick.choice((0, 1, 5, 300))) for _ in range(count)]


@pytest.mark.parametrize("size", [1, 2, 7, 99, 100, 101, 1000])
@pytest.mark.parametrize("length", [0, 1, 100])
def test_windows_hold_what_slices_hold(length, size):
    data = random.Random(length).randbytes(length)
    views = list(iter_views(data, size))
    assert [bytes(view) for view in views] == list(baseline.iter_views(data, size))
    assert all(view.obj is data for view in views)


@pytest.mark.parametrize("prefix", [2, 4, 8])
@pytest.mark.parametrize("seed", range(5))
def test_frames_come_back_in_order_without_a_copy(seed, prefix):
    expected = bodies(seed)
    data = b"".join(frame(body, prefix) for body in expected)
    views = list(iter_frames(data, prefix=prefix))
    assert [bytes(view) for view in views] == expected
    assert list(baseline.iter_frames(data, prefix=prefix)) == expected
    assert all(view.obj is data for view in views)


def test_nothing_in_nothing_out():
    assert list(iter_views(b"", 5)) == [] and list(iter_frames(b"")) == []


def test_a_cut_at_every_byte_reports_where_the_unfinished_frame_starts():
    expected = [b"one", b"", b"three!", b"4"]
    data = b"".join(map(frame, expected))
    starts = [0, 7, 11, 21, len(data)]
    for cut in range(len(data) + 1):
        for walk in (iter_frames, baseline.iter_frames):
            found, stop = [], None
            try:
                for body in walk(data[:cut]):
                    found.append(bytes(body))
            except IncompleteFrame as error:
                stop = error
            complete = sum(start <= cut for start in starts[1:])
            assert found == expected[:complete]
            if cut in starts:
                assert stop is None
                continue
            assert stop is not None and stop.offset == starts[complete]
            assert 1 <= stop.missing <= starts[complete + 1] - cut
            assert str(stop.offset) in str(stop)
            assert [bytes(b) for b in walk(data[:cut][stop.offset :] + data[cut:])] == (
                expected[complete:]
            )


def test_a_frame_in_a_frame_still_points_into_the_first_buffer():
    data = frame(frame(b"kind") + frame(b"body" * 100))
    (message,) = iter_frames(data)
    kind, body = iter_frames(message)
    assert kind == b"kind" and body == b"body" * 100
    assert body.obj is data


def test_a_claimed_length_above_the_limit_is_refused_before_its_bytes_arrive():
    data = frame(b"small") + b"\xff\xff\xff\xff"
    walk = iter_frames(data, max_frame=5)
    assert next(walk) == b"small"
    with pytest.raises(ValueError, match="more than 5") as caught:
        next(walk)
    assert not isinstance(caught.value, IncompleteFrame)


def test_a_view_of_a_writable_buffer_sees_changes_and_blocks_resizing():
    data = bytearray(frame(b"abc"))
    (view,) = iter_frames(data)
    data[4] = ord("x")
    assert view == b"xbc"
    with pytest.raises(BufferError):
        data.append(1)
    view.release()
    data.append(1)


def test_a_view_keeps_the_buffer_alive():
    view = next(iter_views(bytes(range(50)), 10))
    assert bytes(view) == bytes(range(10))
    assert len(view.obj) == 50


def test_other_item_sizes_are_walked_as_bytes():
    numbers = array("I", [1, 2, 3])
    assert b"".join(iter_views(memoryview(numbers), 5)) == numbers.tobytes()


def test_wrong_arguments_are_refused_at_the_call():
    with pytest.raises(ValueError, match="size"):
        iter_views(b"abc", 0)
    with pytest.raises(ValueError, match="prefix"):
        iter_frames(b"abc", prefix=0)
