import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.stand_in_capture import BufferFull, Dropped, StandInCapture, baseline


class Paths:
    """Records who processed what. ``light_gate`` holds the light path back."""

    def __init__(self, load_seconds=0.0, load_error=None):
        self.log = []
        self.heavy_calls = 0
        self.light_gate = asyncio.Event()
        self.light_gate.set()
        self.load_gate = asyncio.Event()
        self.load_error = load_error
        self.load_cancelled = False

    async def light(self, unit):
        await self.light_gate.wait()
        self.log.append(("light", unit))
        return unit

    async def heavy(self, unit):
        self.heavy_calls += 1
        self.log.append(("heavy", unit))
        return unit

    async def load(self):
        try:
            await self.load_gate.wait()
        except asyncio.CancelledError:
            self.load_cancelled = True
            raise
        if self.load_error:
            raise self.load_error
        return self.heavy


def run(body):
    run_virtual(body, strict=True)


async def settle():
    for _ in range(10):
        await asyncio.sleep(0)


def test_the_unit_in_progress_stays_light_and_the_waiting_ones_go_heavy_in_order():
    async def body():
        paths = Paths()
        paths.light_gate.clear()
        async with StandInCapture(paths.light, paths.load) as capture:
            futures = [capture.put(unit) for unit in range(4)]
            await settle()
            assert capture.waiting == 3 and not capture.ready
            paths.load_gate.set()
            await settle()
            paths.light_gate.set()
            later = capture.put(4)
            results = await asyncio.gather(*futures, later)
        assert paths.log == [("light", 0)] + [("heavy", unit) for unit in range(1, 5)]
        assert [(r.value, r.heavy) for r in results] == [(0, False)] + [
            (u, True) for u in range(1, 5)
        ]

    run(body())


def test_an_empty_buffer_triggers_nothing():
    async def body():
        paths = Paths()
        async with StandInCapture(paths.light, paths.load) as capture:
            paths.load_gate.set()
            await settle()
            assert capture.ready and paths.heavy_calls == 0

    run(body())


def test_if_loading_fails_the_light_path_goes_on_and_the_error_is_visible(caplog):
    async def body():
        paths = Paths(load_error=OSError("no model"))
        paths.load_gate.set()
        async with StandInCapture(paths.light, paths.load) as capture:
            assert not (await capture.put(1)).heavy
            assert not (await capture.put(2)).heavy
            assert capture.load_error is paths.load_error and not capture.ready

    run(body())
    assert "loading failed" in caplog.text


@pytest.mark.parametrize("policy", ["reject", "drop_oldest"])
def test_a_full_buffer_follows_its_policy(policy):
    async def body():
        paths = Paths()
        paths.light_gate.clear()
        async with StandInCapture(paths.light, paths.load, capacity=2, on_full=policy) as capture:
            first = capture.put(0)
            await settle()
            waiting = [capture.put(1), capture.put(2)]
            if policy == "reject":
                with pytest.raises(BufferFull):
                    capture.put(3)
                expected = [0, 1, 2]
            else:
                waiting.append(capture.put(3))
                with pytest.raises(Dropped):
                    await waiting.pop(0)
                expected = [0, 2, 3]
            paths.light_gate.set()
            await asyncio.gather(first, *waiting)
        assert [unit for _, unit in paths.log] == expected
        assert capture.counts.refused + capture.counts.dropped == 1

    run(body())


def test_closing_processes_what_waits_and_stops_loading():
    async def body():
        paths = Paths()
        capture = StandInCapture(paths.light, paths.load)
        with pytest.raises(RuntimeError):
            capture.put(0)
        capture.start()
        futures = [capture.put(unit) for unit in range(3)]
        await capture.aclose()
        assert [f.result().value for f in futures] == [0, 1, 2]
        assert paths.load_cancelled
        with pytest.raises(RuntimeError):
            capture.put(3)
        await capture.aclose()

    run(body())


def test_a_cancelled_close_cancels_what_is_left():
    async def body():
        paths = Paths()
        paths.light_gate.clear()
        capture = StandInCapture(paths.light, paths.load)
        capture.start()
        futures = [capture.put(unit) for unit in range(3)]
        closing = asyncio.create_task(capture.aclose())
        await settle()
        closing.cancel()
        with pytest.raises(asyncio.CancelledError):
            await closing
        assert all(future.cancelled() for future in futures) and paths.log == []
        assert paths.load_cancelled

    run(body())


@pytest.mark.parametrize("error", [ValueError("bad unit"), asyncio.CancelledError()])
def test_a_failed_unit_fails_alone(error):
    async def body():
        async def light(unit):
            if unit == 1:
                raise error
            return unit

        paths = Paths()
        async with StandInCapture(light, paths.load) as capture:
            futures = [capture.put(unit) for unit in range(3)]
            results = await asyncio.gather(*futures, return_exceptions=True)
        assert [results[0].value, results[2].value] == [0, 2]
        assert isinstance(results[1], type(error)) and capture.counts.failed == 1

    run(body())


def test_a_cancelled_future_does_not_lose_the_unit():
    async def body():
        paths = Paths()
        async with StandInCapture(paths.light, paths.load) as capture:
            capture.put(0).cancel()
        assert paths.log == [("light", 0)]

    run(body())


@pytest.mark.parametrize("seed", range(100))
def test_random_arrivals_are_processed_once_in_order(seed):
    async def body():
        pick = random.Random(seed)
        log = []

        def path(name):
            async def process(unit):
                await asyncio.sleep(pick.choice([0, 0.1, 1.0]))
                log.append((name, unit))
                return unit

            return process

        async def load():
            await asyncio.sleep(pick.uniform(0, 5))
            return path("heavy")

        units = pick.randint(0, 30)
        async with StandInCapture(path("light"), load) as capture:
            for unit in range(units):
                capture.put(unit)
                await asyncio.sleep(pick.choice([0, 0.05, 0.5]))
        assert [unit for _, unit in log] == list(range(units))
        names = [name for name, _ in log]
        assert names == sorted(names, reverse=True)  # light first, then heavy only

    run(body())


def test_the_baseline_and_the_arguments():
    async def body():
        paths = Paths()
        paths.load_gate.set()
        async with baseline.LoadThenProcess(paths.load) as usual:
            results = await asyncio.gather(*[usual.put(unit) for unit in range(3)])
        assert paths.log == [("heavy", 0), ("heavy", 1), ("heavy", 2)]
        assert all(result.heavy for result in results)
        for options in ({"capacity": 0}, {"on_full": "wait"}):
            with pytest.raises(ValueError):
                StandInCapture(paths.light, paths.load, **options)

    run(body())
