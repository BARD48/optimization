import asyncio
import math
import time

import pytest

from velopt.measurement.loop_lag import LoopLagProbe, baseline


class HandLoop:
    """An event loop that runs a timer when the test says so, on the test's own clock."""

    def __init__(self):
        self.now, self.timers = 50.0, []

    def clock(self):
        return self.now

    def call_later(self, delay, callback, *arguments):
        timer = Timer(self.now + delay, callback, arguments)
        self.timers.append(timer)
        return timer

    def fire(self, late=0.0):
        timer = next(t for t in self.timers if not t.cancelled and not t.done)
        self.now = timer.due + late
        timer.done = True
        timer.callback(*timer.arguments)

    @property
    def waiting(self):
        return [t for t in self.timers if not t.cancelled and not t.done]


class Timer:
    def __init__(self, due, callback, arguments):
        self.due, self.callback, self.arguments = due, callback, arguments
        self.cancelled = self.done = False

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def loop(monkeypatch):
    loop = HandLoop()
    monkeypatch.setattr(asyncio, "get_running_loop", lambda: loop)
    return loop


def test_lateness_is_counted_exactly(loop):
    probe = LoopLagProbe(interval=0.5, bounds=(0.01, 0.1, 1.0), clock=loop.clock)
    probe.start()
    for late in (0.0, 0.005, 0.05, 0.05, 0.7, 3.0):
        loop.fire(late)
    seen = probe.summary()
    assert seen.beats == 6
    assert seen.worst == pytest.approx(3.0) and seen.total == pytest.approx(3.805)
    assert seen.mean == pytest.approx(3.805 / 6)
    assert seen.buckets == ((0.01, 2), (0.1, 2), (1.0, 1), (math.inf, 1))


def test_a_long_stall_is_one_late_beat_and_no_burst(loop):
    probe = LoopLagProbe(interval=0.1, clock=loop.clock)
    probe.start()
    loop.fire(late=10.0)
    assert len(loop.waiting) == 1
    assert loop.waiting[0].due == pytest.approx(loop.now + 0.1)
    loop.fire()
    assert probe.summary().beats == 2


def test_an_early_timer_is_not_negative_lateness(loop):
    probe = LoopLagProbe(interval=0.1, clock=loop.clock)
    probe.start()
    loop.fire(late=-0.01)
    assert probe.summary().worst == 0 and probe.summary().total == 0


def test_a_stall_that_lasts_until_the_stop_is_counted(loop):
    probe = LoopLagProbe(interval=0.1, clock=loop.clock)
    probe.start()
    loop.now += 2.1
    assert probe.stop().worst == pytest.approx(2.0)
    assert probe.stop().beats == 1  # a second stop changes nothing


def test_stopping_early_adds_no_beat(loop):
    probe = LoopLagProbe(interval=0.1, clock=loop.clock)
    probe.start()
    loop.now += 0.05
    seen = probe.stop()
    assert seen.beats == 0 and seen.mean is None and not loop.waiting


def test_it_can_start_again_after_a_stop_but_not_twice(loop):
    probe = LoopLagProbe(interval=0.1, clock=loop.clock)
    probe.start()
    with pytest.raises(RuntimeError, match="already"):
        probe.start()
    probe.stop()
    probe.start()
    loop.fire()
    assert probe.stop().beats == 1


def test_a_known_stall_is_found_in_a_real_loop():
    async def run():
        async with LoopLagProbe(interval=0.01) as probe:
            await asyncio.sleep(0.03)
            time.sleep(0.2)  # noqa: ASYNC251  the fault to be found
            await asyncio.sleep(0.03)
        return probe.summary()

    seen = asyncio.run(asyncio.wait_for(run(), 10))
    assert 0.18 <= seen.worst < 2
    assert seen.beats >= 2


@pytest.mark.parametrize("ending", ["error", "cancel"])
def test_nothing_is_left_in_the_loop_however_it_ends(ending):
    async def run():
        beats = []

        async def body(ready):
            async with LoopLagProbe(interval=0.001) as probe:
                beats.append(probe)
                ready.set()
                if ending == "error":
                    raise KeyError("x")
                await asyncio.Event().wait()

        ready = asyncio.Event()
        task = asyncio.create_task(body(ready))
        await ready.wait()
        if ending == "cancel":
            task.cancel()
        with pytest.raises((KeyError, asyncio.CancelledError)):
            await task
        before = beats[0].summary().beats
        await asyncio.sleep(0.03)
        assert beats[0].summary().beats == before

    asyncio.run(asyncio.wait_for(run(), 10))


def test_it_needs_a_running_loop():
    with pytest.raises(RuntimeError):
        LoopLagProbe().start()


@pytest.mark.parametrize("arguments", [{"interval": 0}, {"interval": -1}])
def test_a_wrong_interval_is_refused(arguments):
    with pytest.raises(ValueError, match="interval"):
        LoopLagProbe(**arguments)


@pytest.mark.parametrize("bounds", [(), (0.2, 0.1), (0.1, 0.1)])
def test_wrong_bounds_are_refused(bounds):
    with pytest.raises(ValueError, match="bounds"):
        LoopLagProbe(bounds=bounds)


def test_the_mean_of_request_times_hides_the_stall():
    async def run():
        times = baseline.RequestTimes()

        async def request(number):
            if number == 100:
                time.sleep(0.1)  # noqa: ASYNC251
            return number

        answers = [await times.timed(lambda n=n: request(n)) for n in range(200)]
        return answers, times

    answers, times = asyncio.run(run())
    assert answers == list(range(200)) and max(times.seconds) >= 0.09
    assert times.mean < 0.05
