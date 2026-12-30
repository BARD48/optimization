import asyncio
import random

import pytest

from velopt.io.coalesced_writes import WriteCoalescer
from velopt.io.coalesced_writes.baseline import EagerWriter
from velopt.io.coalesced_writes.benchmark import transfer

HOUR = 3600.0


def run(coroutine):
    async def guarded():
        result = await asyncio.wait_for(coroutine, 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    return asyncio.run(guarded())


class Sink:
    def __init__(self, fail_at=None):
        self.pieces, self.fail_at, self.called = [], fail_at, asyncio.Event()

    async def __call__(self, data):
        self.called.set()
        if len(self.pieces) == self.fail_at:
            raise ConnectionResetError("gone")
        self.pieces.append(data)


@pytest.mark.parametrize("max_bytes", [1, 7, 100, 1 << 20])
def test_same_bytes_in_the_same_order(max_bytes):
    pick = random.Random(max_bytes)
    crumbs = [pick.randbytes(pick.randint(0, 30)) for _ in range(500)]

    async def main():
        sink = Sink()
        async with WriteCoalescer(sink, max_bytes=max_bytes, max_delay=0) as out:
            for crumb in crumbs:
                await out.write(crumb)
                if pick.random() < 0.1:
                    await asyncio.sleep(0)
        return sink.pieces

    pieces = run(main())
    assert b"".join(pieces) == b"".join(crumbs)
    assert all(pieces)
    assert len(pieces) <= sum(map(bool, crumbs))


def test_over_a_real_socket():
    crumbs = [bytes([n % 256]) * (n % 5) for n in range(2000)]
    eager, joined = (
        asyncio.run(asyncio.wait_for(transfer(crumbs, make), 5))
        for make in (EagerWriter, WriteCoalescer)
    )
    assert eager.received == joined.received == b"".join(crumbs)
    assert eager.sends == len(crumbs) and joined.sends < len(crumbs) / 100


def test_size_starts_a_send():
    async def main():
        sink = Sink()
        async with WriteCoalescer(sink, max_bytes=10, max_delay=HOUR) as out:
            await out.write(b"123456789")
            for _ in range(5):
                await asyncio.sleep(0)
            assert sink.pieces == []
            await out.write(b"0")
            assert sink.pieces == [b"1234567890"]

    run(main())


def test_time_starts_a_send():
    async def main():
        sink = Sink()
        async with WriteCoalescer(sink, max_bytes=1000, max_delay=0.01) as out:
            await out.write(b"a")
            await out.write(b"b")
            assert not sink.called.is_set()
            await sink.called.wait()
            assert sink.pieces == [b"ab"]
            sink.called.clear()
            await out.write(b"c")
            await sink.called.wait()
            assert sink.pieces == [b"ab", b"c"]

    run(main())


def test_flush_sends_now_and_nothing_twice():
    async def main():
        sink = Sink()
        async with WriteCoalescer(sink, max_delay=HOUR) as out:
            await out.flush()
            await out.write(b"")
            await out.flush()
            assert sink.pieces == []
            await out.write(b"x")
            await out.flush()
            await out.flush()
            assert sink.pieces == [b"x"]
        await out.aclose()
        assert sink.pieces == [b"x"]
        with pytest.raises(RuntimeError):
            await out.write(b"y")

    run(main())


def test_the_buffer_of_the_caller_may_change():
    async def main():
        sink = Sink()
        async with WriteCoalescer(sink, max_delay=HOUR) as out:
            data = bytearray(b"one")
            await out.write(data)
            data[:] = b"two"
            await out.write(memoryview(data))
        assert sink.pieces == [b"onetwo"]

    run(main())


def test_an_error_in_the_block_still_sends_the_rest():
    async def main():
        sink = Sink()
        with pytest.raises(KeyError):
            async with WriteCoalescer(sink, max_delay=HOUR) as out:
                await out.write(b"written")
                raise KeyError
        assert sink.pieces == [b"written"]
        broken = Sink(fail_at=0)
        with pytest.raises(KeyError):  # the first error is reported, not the one of closing
            async with WriteCoalescer(broken, max_delay=HOUR) as out:
                await out.write(b"written")
                raise KeyError

    run(main())


def test_a_failed_send_stops_everything_and_is_reported():
    async def main():
        sink = Sink(fail_at=1)
        out = WriteCoalescer(sink, max_bytes=1)
        await out.write(b"a")
        with pytest.raises(ConnectionResetError):
            await out.write(b"b")
        for call in (out.write(b"c"), out.flush(), out.aclose()):
            with pytest.raises(ConnectionResetError):
                await call
        await out.aclose()
        assert sink.pieces == [b"a"]

    run(main())


def test_a_failure_in_the_background_is_not_lost():
    async def main():
        sink = Sink(fail_at=0)
        with pytest.raises(ConnectionResetError):
            async with WriteCoalescer(sink, max_delay=0) as out:
                await out.write(b"a")
                await sink.called.wait()

    run(main())


def test_a_slow_receiver_slows_the_writer():
    async def main():
        go, running, most = asyncio.Event(), 0, 0
        pieces = []

        async def slow(data):
            nonlocal running, most
            running += 1
            most = max(most, running)
            await go.wait()
            running -= 1
            pieces.append(data)

        async with WriteCoalescer(slow, max_bytes=4, max_delay=0) as out:
            first = asyncio.ensure_future(out.write(b"1234"))
            while not running:
                await asyncio.sleep(0)
            await out.write(b"56")  # fits: waits in the buffer, not in the caller
            second = asyncio.ensure_future(out.write(b"78"))
            for _ in range(5):
                await asyncio.sleep(0)
            assert not first.done() and not second.done()
            go.set()
            await asyncio.gather(first, second)
        assert pieces == [b"1234", b"5678"] and most == 1

    run(main())


def test_cancelling_a_write_does_not_tear_the_piece():
    async def main():
        go, pieces = asyncio.Event(), []

        async def slow(data):
            await go.wait()
            pieces.append(data)

        async with WriteCoalescer(slow, max_bytes=2, max_delay=HOUR) as out:
            task = asyncio.ensure_future(out.write(b"ab"))
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            go.set()
            await out.write(b"c")
        assert b"".join(pieces) == b"abc"

    run(main())


def test_a_receiver_that_hangs_does_not_hold_up_a_timeout():
    async def main():
        stopped = []

        async def never(data):
            try:
                await asyncio.Event().wait()
            finally:
                stopped.append(data)

        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.01), WriteCoalescer(never, max_bytes=1) as out:
                await out.write(b"x")
        assert stopped == [b"x"]

    run(main())


def test_cancelling_the_close_leaves_no_task():
    async def main():
        async def never(data):
            await asyncio.Event().wait()

        out = WriteCoalescer(never, max_delay=HOUR)
        await out.write(b"x")
        task = asyncio.ensure_future(out.aclose())
        for _ in range(3):
            await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run(main())


@pytest.mark.parametrize("options", [{"max_bytes": 0}, {"max_delay": -1}])
def test_wrong_options(options):
    with pytest.raises(ValueError):
        WriteCoalescer(Sink.__call__, **options)
