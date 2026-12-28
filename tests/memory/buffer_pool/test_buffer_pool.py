import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.memory.buffer_pool import BufferPool
from velopt.memory.buffer_pool.baseline import NewBuffers


def address(view):
    """Which buffer a view belongs to: the bytearray behind it."""
    return id(view.obj)


@pytest.mark.parametrize("size", [0, 1, 15, 16, 17, 31, 32, 33, 64, 65, 1000])
def test_the_view_has_exactly_the_size_asked_for(size):
    for pool in (NewBuffers(), BufferPool(smallest=16, largest=64)):
        with pool.take(size) as view:
            assert len(view) == size and not view.readonly
            view[:] = bytes(range(256)) * (size // 256) + bytes(range(size % 256))
            assert view.nbytes == size


def test_a_similar_size_reuses_the_buffer_and_another_class_does_not():
    pool = BufferPool(smallest=16, largest=1024)
    with pool.take(100) as view:
        first = address(view)
    with pool.take(128) as view:
        assert address(view) == first
        assert pool.idle == 0 and pool.idle_bytes == 0
    with pool.take(129) as view:
        assert address(view) != first
    assert pool.idle == 2 and pool.idle_bytes == 128 + 256


def test_sizes_that_are_no_powers_of_two_are_rounded_up():
    pool = BufferPool(smallest=5, largest=100)
    with pool.take(100):
        pass
    assert pool.idle_bytes == 128
    with pool.take(1):
        pass
    assert pool.idle_bytes == 128 + 8


def test_oversize_requests_are_served_but_not_kept():
    pool = BufferPool(smallest=16, largest=64)
    with pool.take(65) as view:
        assert len(view) == 65
    assert pool.idle == 0


def test_the_count_and_the_bytes_kept_are_bounded_and_the_oldest_goes_first():
    pool = BufferPool(smallest=16, largest=1024, max_idle=3, max_idle_bytes=600)
    views = [pool.take(16) for _ in range(5)]
    for view in views:
        view.__enter__()
    for view in views:
        view.__exit__(None, None, None)
    assert pool.idle == 3 and pool.idle_bytes == 48
    with pool.take(512):
        pass
    assert pool.idle == 3 and pool.idle_bytes == 512 + 32
    with pool.take(256):
        pass
    assert pool.idle_bytes <= 600
    with pool.take(1024):  # alone above the bound in bytes
        pass
    assert pool.idle_bytes <= 600


def test_a_pool_that_keeps_nothing_still_works():
    pool = BufferPool(max_idle=0)
    with pool.take(10) as view:
        view[:] = b"0123456789"
    assert pool.idle == 0


def test_the_view_is_unusable_after_its_block():
    pool = BufferPool()
    with pool.take(8) as view:
        view[0] = 1
    with pytest.raises(ValueError):
        view[0]
    with pytest.raises(ValueError):
        bytes(view)


def test_an_exception_returns_the_buffer_and_passes_through():
    pool = BufferPool()
    with pytest.raises(KeyError), pool.take(8):
        raise KeyError("work failed")
    assert pool.idle == 1


def test_leaving_twice_does_not_return_twice():
    pool = BufferPool()
    lent = pool.take(8)
    lent.__enter__()
    lent.__exit__(None, None, None)
    lent.__exit__(None, None, None)
    assert pool.idle == 1


def test_a_buffer_with_a_living_slice_is_never_lent_again():
    pool = BufferPool()
    with pool.take(100) as view:
        view[:4] = b"mine"
        kept = view[:4]
        first = address(view)
    assert pool.idle == 0
    with pool.take(100) as view:
        assert address(view) != first
        view[:4] = b"next"
    assert bytes(kept) == b"mine"


def test_the_view_may_be_released_early():
    pool = BufferPool()
    with pool.take(100) as view:
        view.release()
    assert pool.idle == 1


def test_zero_clears_what_the_last_user_wrote():
    size = 200_000  # more than one block of zeros
    for zero in (True, False):
        pool = BufferPool(zero=zero)
        with pool.take(size) as view:
            assert not any(view)
            view[:] = b"\xff" * size
        with pool.take(size - 1) as view:
            assert any(view) is not zero


@pytest.mark.parametrize(
    "options",
    [{"smallest": 0}, {"smallest": 10, "largest": 5}, {"max_idle": -1}, {"max_idle_bytes": -1}],
)
def test_wrong_bounds_are_refused(options):
    with pytest.raises(ValueError):
        BufferPool(**options)


def test_a_negative_size_is_refused():
    pool = BufferPool()
    with pytest.raises(ValueError), pool.take(-1):
        raise AssertionError("not reached")
    assert pool.idle == 0


def test_threads_at_the_same_time_get_different_buffers():
    pool, workers = BufferPool(max_idle=8), 6
    together = threading.Barrier(workers, timeout=5)

    def hold(_):
        with pool.take(1000) as view:
            together.wait()
            found = address(view)
            together.wait()
        return found

    with ThreadPoolExecutor(workers) as threads:
        for _ in range(3):
            assert len(set(threads.map(hold, range(workers), timeout=10))) == workers
            assert pool.idle == workers


def test_threads_never_see_each_others_bytes():
    pool = BufferPool(smallest=16, largest=256, max_idle=3)

    def work(seed):
        pick = random.Random(seed)
        for _ in range(200):
            size = pick.randint(1, 300)
            with pool.take(size) as view:
                view[:] = bytes([seed]) * size
                if bytes(view) != bytes([seed]) * size:
                    return False
        return True

    with ThreadPoolExecutor(8) as threads:
        assert all(threads.map(work, range(8), timeout=20))
    assert pool.idle <= 3
    assert pool.idle_bytes == sum(len(buffer) for buffer in pool._idle)
