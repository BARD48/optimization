import asyncio
import logging
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.debounced_job import DebouncedJob


def run(main):
    return run_virtual(main, strict=True)


class Recorder:
    """A job that notes when it began for which key."""

    def __init__(self, seconds=0.0):
        self.seconds, self.runs, self.running = seconds, [], set()
        self.now = asyncio.get_running_loop().time
        self.started = self.now()

    async def __call__(self, key):
        assert key not in self.running
        self.running.add(key)
        self.runs.append((key, round(self.now() - self.started, 3)))
        try:
            await asyncio.sleep(self.seconds)
        finally:
            self.running.discard(key)


def test_one_run_after_the_window_for_all_its_events():
    async def main():
        record = Recorder()
        async with DebouncedJob(record, window=10) as job:
            for _ in range(5):
                job.event("a")
                await asyncio.sleep(1)
            job.event("b")
            await asyncio.sleep(50)
            assert record.runs == [("a", 10), ("b", 15)] and not job._workers
            job.event("a")
            await asyncio.sleep(20)
        assert record.runs == [("a", 10), ("b", 15), ("a", 65)]

    run(main())


def test_a_steady_stream_does_not_put_the_run_off():
    async def main():
        record = Recorder()
        async with DebouncedJob(record, window=10) as job:
            for _ in range(100):
                job.event("a")
                await asyncio.sleep(1)
        assert len(record.runs) in (9, 10, 11)

    run(main())


def test_events_during_a_run_cause_exactly_one_more():
    async def main():
        record = Recorder(seconds=5)
        async with DebouncedJob(record, window=10) as job:
            job.event("a")
            await asyncio.sleep(12)
            for _ in range(3):
                job.event("a")
            await asyncio.sleep(100)
        assert record.runs == [("a", 10), ("a", 25)]

    run(main())


@pytest.mark.parametrize("seed", range(5))
def test_every_event_is_followed_by_a_run_of_its_key(seed):
    async def main():
        pick, record = random.Random(seed), Recorder(seconds=3)
        events = []
        async with DebouncedJob(record, window=5) as job:
            for _ in range(300):
                key = pick.choice("abc")
                events.append((key, round(record.now() - record.started, 3)))
                job.event(key)
                await asyncio.sleep(pick.choice((0, 0.1, 1, 7)))
        for key, at in events:
            assert any(k == key and at <= start for k, start in record.runs)
        assert len(record.runs) < 200
        last = dict(events)
        assert all(max(s for k, s in record.runs if k == key) >= at for key, at in last.items())

    run(main())


def test_closing_runs_what_waits_at_once():
    async def main():
        record = Recorder(seconds=2)
        job = DebouncedJob(record, window=100)
        job.event("a")
        job.event("b")
        await asyncio.sleep(1)
        await job.aclose()
        assert sorted(record.runs) == [("a", 1), ("b", 1)]
        assert record.now() - record.started == pytest.approx(3)
        with pytest.raises(RuntimeError, match="closed"):
            job.event("a")
        await job.aclose()

    run(main())


def test_closing_during_a_run_covers_the_event_that_came_in_it():
    async def main():
        record = Recorder(seconds=10)
        job = DebouncedJob(record, window=5)
        job.event("a")
        await asyncio.sleep(7)
        job.event("a")
        await job.aclose()
        assert record.runs == [("a", 5), ("a", 15)]

    run(main())


def test_closing_without_flush_drops_what_waits_but_not_what_runs():
    async def main():
        finished = []

        async def work(key):
            await asyncio.sleep(10)
            finished.append(key)

        job = DebouncedJob(work, window=5)
        job.event("running")
        await asyncio.sleep(6)
        job.event("running")
        job.event("waiting")
        await job.aclose(flush=False)
        assert finished == ["running"] and not job._workers

    run(main())


def test_an_error_is_reported_and_the_key_still_works(caplog):
    async def main():
        seen = []

        async def broken(key):
            raise LookupError(key)

        async with DebouncedJob(broken, window=1, on_error=lambda *e: seen.append(e)) as job:
            job.event("a")
            await asyncio.sleep(2)
            job.event("a")
        assert [(key, type(error)) for key, error in seen] == [("a", LookupError)] * 2
        async with DebouncedJob(broken, window=1) as job:
            job.event("logged")

    with caplog.at_level(logging.ERROR):
        run(main())
    assert "logged" in caplog.records[0].getMessage()


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_close_cancels_the_runs_and_waits(times):
    async def main():
        cleaned = []

        async def slow(key):
            try:
                await asyncio.sleep(1000)
            finally:
                await asyncio.sleep(1)
                cleaned.append(key)

        job = DebouncedJob(slow, window=1)
        job.event("a")
        await asyncio.sleep(2)
        job.event("a")
        closing = asyncio.create_task(job.aclose())
        for _ in range(times):
            await asyncio.sleep(0.3)
            closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert cleaned == ["a"] and not job._workers

    run(main())


def test_a_worker_that_somebody_else_cancelled_does_not_block_its_key():
    async def main():
        record = Recorder()
        job = DebouncedJob(record, window=1)
        job.event("a")
        (worker,) = job._workers.values()
        worker.cancel()  # before its first step
        await asyncio.wait({worker})
        job.event("a")
        await job.aclose()
        assert len(record.runs) == 1

    run(main())


def test_wrong_window():
    for window in (0, -1):
        with pytest.raises(ValueError, match="window"):
            DebouncedJob(print, window=window)
