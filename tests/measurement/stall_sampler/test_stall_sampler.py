import asyncio
import threading
import time

import pytest

from velopt.measurement.stall_sampler import StallSampler, StallSite, baseline


def watchers():
    return [thread for thread in threading.enumerate() if thread.name == "stall-sampler"]


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not watchers()


def guilty_function(sampler, looks=3, limit=10.0):
    """Blocks until the watcher has looked a few times, however slow this machine is."""
    end = time.perf_counter() + limit
    while time.perf_counter() < end and sum(s.samples for s in sampler.report()) < looks:
        time.sleep(0.002)


def test_the_blocking_function_is_named():
    async def run():
        async with StallSampler(threshold=0.02, interval=0.005) as sampler:
            await asyncio.sleep(0.01)
            start = time.perf_counter()
            guilty_function(sampler)
            blocked = time.perf_counter() - start
            await asyncio.sleep(0.01)
        return sampler.report(), blocked

    sites, blocked = asyncio.run(asyncio.wait_for(run(), 20))
    seen = [s for s in sites if any(name.startswith("guilty_function (") for name in s.stack)]
    assert seen
    assert any(__file__ in name for name in seen[0].stack)
    assert 0 < sum(site.seconds for site in seen) <= blocked + 0.05
    assert sites == sorted(sites, key=lambda site: -site.seconds)


def test_a_healthy_loop_is_never_looked_at():
    async def run():
        async with StallSampler(threshold=30, interval=0.001) as sampler:
            for _ in range(5):
                await asyncio.sleep(0.005)
            assert len(watchers()) == 1
        return sampler.report()

    assert asyncio.run(asyncio.wait_for(run(), 10)) == []


class Overdue(StallSampler):
    """The watcher's step, called by hand on a clock of the test."""

    def __init__(self, **options):
        self.now = 100.0
        super().__init__(clock=lambda: self.now, **options)
        self._thread_id = threading.get_ident()

    def sign_of_life(self):
        self._due = self.now + self._interval

    def look_at(self, now):
        self.now = now
        self._look()


def test_the_weights_add_up_to_the_length_of_the_stall():
    sampler = Overdue(threshold=1.0, interval=0.5)
    sampler.sign_of_life()  # the next one is due at 100.5
    sampler.look_at(101.0)
    sampler.look_at(101.5)
    assert sampler.report() == []  # overdue, but not by more than the threshold
    sampler.look_at(102.0)
    sampler.look_at(102.5)
    sampler.look_at(104.5)
    assert sum(site.seconds for site in sampler.report()) == pytest.approx(4.0)
    assert sum(site.samples for site in sampler.report()) == 3


def test_a_second_stall_is_counted_from_its_own_beginning():
    sampler = Overdue(threshold=1.0, interval=0.5)
    sampler.sign_of_life()
    sampler.look_at(102.5)
    sampler.now = 200.0
    sampler.sign_of_life()
    sampler.look_at(203.5)
    assert sum(site.seconds for site in sampler.report()) == pytest.approx(2.0 + 3.0)


def test_the_number_of_stacks_and_their_depth_are_limited():
    sampler = Overdue(threshold=1.0, interval=0.5, max_sites=2, depth=4)
    sampler.sign_of_life()

    def first(now):
        sampler.look_at(now)

    def second(now):
        sampler.look_at(now)

    def third(now):
        sampler.look_at(now)

    for number, look in enumerate((first, second, third, first, third)):
        look(110.0 + number)
    counts = {
        site.where if len(site.stack) == 1 else site.stack[2]: site for site in sampler.report()
    }
    assert {name.partition(" ")[0]: site.samples for name, site in counts.items()} == {
        "first": 2,
        "second": 1,
        "other": 2,
    }
    assert max(len(site.stack) for site in counts.values()) == 4


def test_stop_may_be_repeated_and_start_may_not():
    async def run():
        sampler = StallSampler(threshold=30)
        assert sampler.stop() == []
        sampler.start()
        with pytest.raises(RuntimeError, match="already"):
            sampler.start()
        sampler.stop()
        sampler.stop()
        sampler.start()  # after a stop it may begin again
        sampler.stop()

    asyncio.run(asyncio.wait_for(run(), 10))


@pytest.mark.parametrize("ending", ["error", "cancel"])
def test_the_thread_ends_however_the_block_ends(ending):
    async def run():
        ready = asyncio.Event()

        async def body():
            async with StallSampler(threshold=30, interval=0.001):
                ready.set()
                if ending == "error":
                    raise KeyError("x")
                await asyncio.Event().wait()

        task = asyncio.create_task(body())
        await ready.wait()
        if ending == "cancel":
            task.cancel()
        with pytest.raises((KeyError, asyncio.CancelledError)):
            await task
        assert not watchers()

    asyncio.run(asyncio.wait_for(run(), 10))


def test_it_needs_a_running_loop_and_starts_no_thread_without():
    with pytest.raises(RuntimeError):
        StallSampler().start()
    assert not watchers()


@pytest.mark.parametrize(
    "options", [{"threshold": 0}, {"interval": -1}, {"depth": 0}, {"max_sites": 0}]
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError):
        StallSampler(**options)


def test_an_unknown_stack_still_has_a_name():
    assert StallSite((), 1.0, 1).where == "unknown"


def test_the_baseline_knows_the_time_but_no_name():
    async def run():
        async with baseline.LateCallback(interval=0.005) as late:
            await asyncio.sleep(0.01)
            time.sleep(0.1)  # noqa: ASYNC251  the fault to be found
        return late

    assert asyncio.run(run()).stalled >= 0.08
