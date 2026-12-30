import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.concurrency.dedicated_thread import OwnerThread
from velopt.concurrency.dedicated_thread.baseline import LockedCalls

LIMIT = 5


class Library:
    """Notes every call, the thread it came from, and whether two ever overlapped."""

    def __init__(self):
        self.log, self.threads, self.busy = [], set(), False
        self.opening, self.go_on = threading.Event(), threading.Event()
        self.go_on.set()

    def use(self, name):
        assert not self.busy, "two calls at once"
        self.busy = True
        self.threads.add(threading.get_ident())
        self.log.append(name)
        self.busy = False
        return name

    def open(self, name="thing"):
        self.opening.set()
        assert self.go_on.wait(LIMIT)
        return self.use(f"open {name}").removeprefix("open ")

    def close(self, thing):
        self.use(f"close {thing}")


def run(main):
    return asyncio.run(asyncio.wait_for(main, LIMIT))


def test_calls_from_many_threads_and_tasks_run_one_by_one_in_one_thread():
    library = Library()
    with OwnerThread() as owner:

        async def tasks(start):
            await asyncio.gather(
                *(owner.call_async(library.use, n) for n in range(start, start + 100))
            )

        def job(part):
            if part % 2:
                asyncio.run(tasks(part * 100))
            else:
                for number in range(part * 100, part * 100 + 100):
                    assert owner.call(library.use, number) == number

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(job, range(8)))
    assert sorted(library.log) == list(range(800))
    assert len(library.threads) == 1
    assert threading.get_ident() not in library.threads
    for part in range(8):  # each caller's own calls keep their order
        own = [number for number in library.log if number // 100 == part]
        assert own == sorted(own)


@pytest.mark.parametrize("make", [LockedCalls, OwnerThread])
def test_same_results_as_with_a_lock(make):
    def connect():
        connection = sqlite3.connect(":memory:", check_same_thread=make is OwnerThread)
        connection.execute("CREATE TABLE t (n INTEGER)")
        return connection

    with make() as calls, calls.opened(connect, sqlite3.Connection.close) as connection:
        with ThreadPoolExecutor(4) as pool:
            for number in range(100):
                pool.submit(calls.call, connection.execute, "INSERT INTO t VALUES (?)", (number,))
        rows = calls.call(lambda: connection.execute("SELECT n FROM t ORDER BY n").fetchall())
    assert rows == [(number,) for number in range(100)]


def test_an_error_goes_to_its_caller_only():
    with OwnerThread() as owner:
        with pytest.raises(ZeroDivisionError):
            owner.call(divmod, 1, 0)
        with pytest.raises(ValueError, match="invalid literal"):
            run(owner.call_async(int, "x"))
        assert owner.call(int, "ff", base=16) == 255


def test_a_call_made_inside_a_call_runs_at_once():
    library = Library()
    with OwnerThread() as owner:

        def outer():
            library.log.append("outer")
            with owner.opened(library.open, library.close) as thing:
                owner.call(library.use, f"use {thing}")
            return owner.call(library.log.copy)

        assert owner.call(outer) == ["outer", "open thing", "use thing", "close thing"]
        with pytest.raises(RuntimeError, match="its own end"):
            owner.call(owner.stop)
        assert owner.call(len, "abc") == 3


@pytest.mark.parametrize("asynchronous", [False, True])
def test_opened_things_are_closed_after_the_block_and_after_an_error(asynchronous):
    library = Library()

    async def block(owner, fail):
        if asynchronous:
            async with owner.opened_async(library.open, library.close) as thing:
                await owner.call_async(library.use, thing)
                assert not fail, "body"
        else:
            with owner.opened(library.open, library.close) as thing:
                owner.call(library.use, thing)
                assert not fail, "body"

    with OwnerThread() as owner:
        run(block(owner, False))
        with pytest.raises(AssertionError, match="body"):
            run(block(owner, True))
        assert library.log == ["open thing", "thing", "close thing"] * 2
    assert len(library.threads) == 1


def test_a_caller_cancelled_while_opening_leaves_at_once_and_the_thing_is_closed():
    library = Library()
    library.go_on.clear()

    async def main():
        async def use():
            async with owner.opened_async(library.open, library.close):
                raise AssertionError("never opened for this caller")

        caller = asyncio.create_task(use())
        assert await asyncio.to_thread(library.opening.wait, LIMIT)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        assert library.log == []  # still opening: the caller did not wait for it
        library.go_on.set()
        assert await owner.call_async(library.use, "next") == "next"

    with OwnerThread() as owner:
        run(main())
        assert library.log == ["open thing", "close thing", "next"]


def test_a_caller_cancelled_before_opening_begins_opens_nothing():
    library, hold, begun = Library(), threading.Event(), threading.Event()

    async def main():
        async def use():
            async with owner.opened_async(library.open, library.close):
                raise AssertionError("not reached")

        caller = asyncio.create_task(use())
        await asyncio.sleep(0)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller

    with OwnerThread() as owner:
        owner.submit(lambda: (begun.set(), hold.wait(LIMIT)))
        assert begun.wait(LIMIT)
        run(main())
        hold.set()
    assert library.log == []


def test_a_caller_cancelled_in_its_block_and_again_while_closing_still_gets_its_close():
    library, hold, begun = Library(), threading.Event(), threading.Event()

    async def main():
        inside = asyncio.Event()

        async def use():
            async with owner.opened_async(library.open, library.close):
                inside.set()
                await asyncio.Event().wait()

        caller = asyncio.create_task(use())
        await inside.wait()
        owner.submit(lambda: (begun.set(), hold.wait(LIMIT)))  # the close has to queue up
        assert await asyncio.to_thread(begun.wait, LIMIT)
        for _ in range(2):
            caller.cancel()
            for _ in range(3):
                await asyncio.sleep(0)
        assert caller.done() and caller.cancelled()
        assert library.log == ["open thing"]
        hold.set()

    with OwnerThread() as owner:
        run(main())
    assert library.log == ["open thing", "close thing"]


def test_stop_finishes_queued_calls_closes_what_is_open_and_refuses_more():
    library, before = Library(), threading.active_count()
    owner = OwnerThread()
    first = owner.opened(lambda: library.open("a"), library.close)
    second = owner.opened(lambda: library.open("b"), library.close)
    first.__enter__()
    second.__enter__()
    queued = [owner.submit(library.use, number) for number in range(5)]
    owner.stop()
    owner.stop()
    assert all(future.done() for future in queued)
    assert library.log == ["open a", "open b", 0, 1, 2, 3, 4, "close b", "close a"]
    assert threading.active_count() == before
    with pytest.raises(RuntimeError, match="stopped"):
        owner.call(library.use, "late")
    second.__exit__(None, None, None)  # the blocks end later: nothing is closed twice
    first.__exit__(None, None, None)
    assert library.log[-1] == "close a"


def test_a_failing_close_is_reported_and_does_not_keep_others_open():
    library = Library()

    def broken(thing):
        raise OSError(f"cannot close {thing}")

    owner = OwnerThread()
    with pytest.raises(OSError, match="cannot close one"), owner.opened(lambda: "one", broken):
        assert owner.call(len, "") == 0
    blocks = [owner.opened(library.open, library.close), owner.opened(lambda: "two", broken)]
    for block in blocks:
        block.__enter__()
    with pytest.raises(OSError, match="cannot close two"):
        owner.stop()
    assert library.log == ["open thing", "close thing"]
    owner.stop()


def test_a_failing_open_leaves_nothing_to_close():
    def broken():
        raise OSError("cannot open")

    async def main():
        async with owner.opened_async(broken, closed.append):
            raise AssertionError("not reached")

    closed = []
    with OwnerThread() as owner:
        with pytest.raises(OSError, match="cannot open"), owner.opened(broken, closed.append):
            raise AssertionError("not reached")
        with pytest.raises(OSError, match="cannot open"):
            run(main())
    assert closed == []


def test_the_lock_loses_what_was_opened_for_a_cancelled_caller():
    """Why the baseline is not enough."""
    library = Library()
    library.go_on.clear()

    async def main():
        async def use():
            async with LockedCalls().opened_async(library.open, library.close):
                raise AssertionError("not reached")

        caller = asyncio.create_task(use())
        assert await asyncio.to_thread(library.opening.wait, LIMIT)
        caller.cancel()
        with pytest.raises(asyncio.CancelledError):
            await caller
        library.go_on.set()

    run(main())
    assert library.log == ["open thing"]
