"""Simulated time must be exact, or every simulated figure would depend on the machine."""

import asyncio
import time

import pytest

from velopt.bench.virtual_time import run_virtual


def test_timers_fire_exactly_when_due_even_close_together():
    async def main():
        loop, seen = asyncio.get_running_loop(), []
        began = loop.time()

        async def one(delay):
            await asyncio.sleep(delay)
            seen.append(round(loop.time() - began, 9))

        await asyncio.gather(*(one(delay) for delay in (0.02, 0.001, 0.0011, 0.005, 3600)))
        return seen

    began = time.monotonic()
    assert run_virtual(main()) == [0.001, 0.0011, 0.005, 0.02, 3600]
    assert time.monotonic() - began < 60


def test_waiting_for_something_that_cannot_come_fails_at_once():
    async def main():
        await asyncio.get_running_loop().create_future()

    with pytest.raises(RuntimeError, match="no timer is left"):
        run_virtual(main())


def test_strict_reports_what_is_left_behind():
    async def leaves_a_task():
        asyncio.get_running_loop().keep = asyncio.create_task(asyncio.sleep(10))

    async def leaves_an_error():
        async def fail():
            raise ValueError("nobody looks")

        failed = asyncio.create_task(fail())
        await asyncio.sleep(1)
        assert failed.done()

    for main, message in ((leaves_a_task, "tasks left"), (leaves_an_error, "errors nobody")):
        with pytest.raises(AssertionError, match=message):
            run_virtual(main(), strict=True)
    run_virtual(leaves_a_task())
