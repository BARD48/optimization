import asyncio
import contextvars
import hashlib
import math
import os
import threading
import zlib

import pytest

from velopt.concurrency.off_loop import HeavyPool, HeavyPoolBusy, baseline, run_heavy

LIMIT = 5


def run(main):
    return asyncio.run(asyncio.wait_for(main, LIMIT))


async def turns(count=5):
    for _ in range(count):
        await asyncio.sleep(0)


class Job:
    """Work in a thread that says when it began and ends when it is told to."""

    def __init__(self):
        self.begun, self.finish, self.ended = (threading.Event() for _ in range(3))

    def __call__(self, result=None):
        self.begun.set()
        assert self.finish.wait(LIMIT)
        self.ended.set()
        return result

    async def running(self):
        assert await asyncio.to_thread(self.begun.wait, LIMIT)


def test_same_results_as_on_the_loop():
    async def main():
        blocks = [os.urandom(50_000) for _ in range(20)]
        async with HeavyPool("thread", 3) as pool:
            for function in (zlib.crc32, zlib.compress, len):
                usual = [await baseline.run_heavy(function, block) for block in blocks]
                calls = (run_heavy(function, block, pool=pool) for block in blocks)
                assert await asyncio.gather(*calls) == usual
            assert await run_heavy(int, "ff", base=16, pool=pool) == 255

    run(main())


def test_the_loop_goes_on_while_a_job_runs():
    async def main():
        job = Job()
        async with HeavyPool("thread", 1) as pool:
            call = asyncio.create_task(run_heavy(job, "done", pool=pool))
            await job.running()
            job.finish.set()  # only a loop that is not blocked gets here
            assert await call == "done"

    run(main())


def test_a_process_computes_and_reports_errors_too():
    async def main():
        async with HeavyPool("process", 1) as pool:
            assert await run_heavy(os.getpid, pool=pool) != os.getpid()
            assert await run_heavy(math.factorial, 50, pool=pool) == math.factorial(50)
            with pytest.raises(ValueError, match="negative"):
                await run_heavy(math.factorial, -1, pool=pool)
            assert await run_heavy(math.isqrt, 99, pool=pool) == 9  # the pool still works

    asyncio.run(asyncio.wait_for(main(), 30))


def test_an_error_is_raised_and_frees_the_worker():
    async def main():
        async with HeavyPool("thread", 1, max_waiting=0) as pool:
            for _ in range(5):
                with pytest.raises(TypeError):
                    await run_heavy(hashlib.sha256, "text", pool=pool)
            assert await run_heavy(len, "text", pool=pool) == 4

    run(main())


def test_no_more_jobs_than_workers_and_no_more_waiting_than_allowed():
    async def main():
        jobs = [Job() for _ in range(4)]
        async with HeavyPool("thread", 2, max_waiting=2) as pool:
            calls = [
                asyncio.create_task(run_heavy(job, n, pool=pool)) for n, job in enumerate(jobs)
            ]
            await jobs[0].running()
            await jobs[1].running()
            assert pool.waiting == 2
            assert not jobs[2].begun.is_set() and not jobs[3].begun.is_set()
            with pytest.raises(HeavyPoolBusy, match="2 callers wait"):
                await run_heavy(len, "", pool=pool)
            for job in jobs:
                job.finish.set()
            assert await asyncio.gather(*calls) == [0, 1, 2, 3]
            assert pool.waiting == 0
            assert await run_heavy(len, "", pool=pool) == 0

    run(main())


def test_a_caller_that_leaves_while_waiting_never_runs():
    async def main():
        first, ran = Job(), []
        async with HeavyPool("thread", 1) as pool:
            running = asyncio.create_task(run_heavy(first, pool=pool))
            await first.running()
            leaver = asyncio.create_task(run_heavy(ran.append, 1, pool=pool))
            await turns()
            leaver.cancel()
            with pytest.raises(asyncio.CancelledError):
                await leaver
            assert pool.waiting == 0
            first.finish.set()
            await running
            assert await run_heavy(len, "abc", pool=pool) == 3
        assert ran == []

    run(main())


def test_a_running_job_keeps_its_worker_after_its_caller_left():
    async def main():
        job = Job()
        async with HeavyPool("thread", 1, max_waiting=1) as pool:
            leaver = asyncio.create_task(run_heavy(job, pool=pool))
            await job.running()
            leaver.cancel()
            with pytest.raises(asyncio.CancelledError):
                await leaver  # the caller does not wait for the job
            assert not job.ended.is_set()
            following = asyncio.create_task(run_heavy(job.ended.is_set, pool=pool))
            await turns()
            assert pool.waiting == 1  # the worker is still taken
            job.finish.set()
            assert await following

    run(main())


def test_a_job_that_outlives_its_loop_ends_quietly(caplog):
    job, pools = Job(), []

    async def main():
        pools.append(HeavyPool("thread", 1))
        call = asyncio.create_task(run_heavy(job, pool=pools[0]))
        await job.running()
        call.cancel()

    run(main())
    job.finish.set()
    pools[0].close()
    assert job.ended.is_set()
    assert not caplog.records


def test_context_variables_reach_a_thread():
    async def main():
        name = contextvars.ContextVar("name", default="none")
        name.set("request 7")
        async with HeavyPool("thread", 1) as pool:
            assert await run_heavy(name.get, pool=pool) == "request 7"

    run(main())


def test_a_closed_pool_refuses_and_leaves_no_thread():
    async def main():
        async with HeavyPool("thread", 2) as pool:
            await asyncio.gather(*(run_heavy(len, "x", pool=pool) for _ in range(4)))
        for _ in range(3):  # each refusal gives its place back
            with pytest.raises(RuntimeError, match="shutdown"):
                await run_heavy(len, "x", pool=pool)

    before = threading.active_count()
    run(main())
    assert threading.active_count() == before


@pytest.mark.parametrize("arguments", [("fibre", 1), ("thread", 0), ("process", -1)])
def test_wrong_pools_are_refused(arguments):
    with pytest.raises(ValueError, match="must be"):
        HeavyPool(*arguments)
