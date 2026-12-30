import threading

import pytest

from velopt.reliability.progress_heartbeat import JobPulse, JobState, Pulse, PulseWatch
from velopt.reliability.progress_heartbeat.baseline import FixedTimeout
from velopt.reliability.progress_heartbeat.benchmark import SUITE, make


class World:
    """A worker, a store with one row, and a watcher whose clock has nothing to do with it."""

    def __init__(self):
        self.now, self.sent = 0.0, []
        self.worker = self.start()
        self.watch = PulseWatch(stalled_after=30, slow_after=100, clock=lambda: self.now - 5e6)

    def start(self):
        return JobPulse(self.sent.append, every=5, clock=lambda: self.now)

    def look(self):
        return self.watch.see("job", self.sent[-1] if self.sent else None)


@pytest.fixture
def world():
    return World()


def test_a_long_job_that_gets_on_is_never_taken_for_dead(world):
    for _ in range(1000):
        world.now += 20
        world.worker.advance()
        assert world.look() is JobState.WORKING


def test_no_pulse_means_stalled_at_the_exact_limit(world):
    world.worker.advance()
    assert world.look() is JobState.WORKING
    world.now += 29.9
    assert world.look() is JobState.WORKING
    world.now += 0.1
    assert world.look() is JobState.STALLED and world.watch.state("job") is JobState.STALLED


def test_pulses_without_work_mean_slow_and_work_ends_it(world):
    world.worker.advance()
    world.look()
    states = []
    for _ in range(12):
        world.now += 10
        world.worker.alive()
        states.append(world.look())
    assert states == [JobState.WORKING] * 9 + [JobState.SLOW] * 3
    world.now += 10
    world.worker.advance()
    assert world.look() is JobState.WORKING


def test_a_slow_job_that_falls_silent_is_stalled(world):
    world.worker.advance()
    world.look()
    for _ in range(11):
        world.now += 10
        world.worker.alive()
        world.look()
    assert world.watch.state("job") is JobState.SLOW
    world.now += 30
    assert world.look() is JobState.STALLED


def test_draining_keeps_the_pulse(world):
    world.worker.advance()
    world.worker.drain()  # published at once, although the last pulse is new
    assert world.look() is JobState.DRAINING
    for _ in range(20):
        world.now += 25
        world.worker.advance()
        assert world.look() is JobState.DRAINING
    assert world.sent[-1].phase == "draining"
    world.now += 30
    assert world.look() is JobState.STALLED
    assert world.worker.finish()
    world.now += 1000
    assert world.look() is JobState.DONE


def test_a_job_that_never_starts_is_noticed_too(world):
    assert world.look() is JobState.WORKING
    world.now += 30
    assert world.look() is JobState.STALLED
    world.worker.advance()
    assert world.look() is JobState.WORKING


def test_a_restart_with_the_same_counters_is_a_sign_of_life(world):
    world.worker.advance()
    world.look()
    world.now += 30
    assert world.look() is JobState.STALLED
    world.worker = world.start()
    world.worker.advance()
    first, second = world.sent
    assert (first.number, first.done) == (second.number, second.done) and first.run != second.run
    assert world.look() is JobState.WORKING


def test_the_store_is_written_at_most_once_per_interval_and_loses_no_work(world):
    for _ in range(1000):
        world.worker.advance(3)
        world.now += 0.1
    assert len(world.sent) == 20
    assert [pulse.number for pulse in world.sent] == list(range(1, 21))
    world.worker.finish()
    assert world.sent[-1].done == 3000


def test_a_store_that_fails_does_not_stop_the_job():
    now, sent, broken = 0.0, [], True

    def publish(pulse):
        if broken:
            raise OSError("store gone")
        sent.append(pulse)

    worker = JobPulse(publish, every=5, clock=lambda: now)
    for _ in range(10):
        worker.advance()  # only the first one is due
    assert worker.lost == 1 and not worker.finish() and worker.lost == 2
    broken = False
    assert worker.finish()
    assert sent[0].done == 10 and sent[0].phase == "done"


def test_only_errors_are_kept_from_the_job():
    def publish(pulse):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        JobPulse(publish).advance()


def test_work_that_hangs_falls_silent():
    before, hangs, release, sent = (
        threading.active_count(),
        threading.Event(),
        threading.Event(),
        [],
    )
    worker = JobPulse(sent.append, every=0)

    def work():
        worker.advance()
        hangs.set()
        assert release.wait(10)
        worker.advance()

    thread = threading.Thread(target=work)
    thread.start()
    assert hangs.wait(10)
    assert threading.active_count() == before + 1  # the pulse has no thread that would go on
    assert len(sent) == 1
    release.set()
    thread.join(10)
    assert not thread.is_alive() and len(sent) == 2


def test_several_threads_of_one_job_lose_no_count():
    sent = []
    worker = JobPulse(sent.append, every=0)
    threads = [
        threading.Thread(target=lambda: [worker.advance() for _ in range(500)]) for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert [pulse.done for pulse in sent] == list(range(1, 4001))


def test_jobs_are_watched_separately_and_can_be_forgotten(world):
    world.watch.see("a", Pulse("r", 1, 1, "running"))
    world.now += 30
    world.watch.see("b", Pulse("r", 1, 1, "running"))
    assert world.watch.state("a") is JobState.STALLED
    assert world.watch.state("b") is JobState.WORKING
    world.watch.forget("a")
    world.watch.forget("never seen")
    with pytest.raises(KeyError):
        world.watch.state("a")


def test_a_fixed_timeout_cannot_be_right_for_both():
    jobs = make(30)
    short, long, pulse = (variant.run(jobs) for variant in SUITE.variants)
    assert short.living_stopped == 6 and long.living_stopped == pulse.living_stopped == 0
    assert max(pulse.noticed_after) <= 45 < min(short.noticed_after)
    assert max(short.noticed_after) < min(long.noticed_after)
    assert len(pulse.finished) == 27


def test_the_usual_way():
    now = 0.0
    watch = FixedTimeout(10, clock=lambda: now)
    watch.start("job")
    now = 9.9
    assert not watch.is_dead("job")
    now = 10.0
    assert watch.is_dead("job")
    watch.finish("job")
    assert not watch.is_dead("job")


def test_impossible_settings_are_refused():
    with pytest.raises(ValueError):
        JobPulse(print, every=-1)
    for stalled, slow in ((0, 5), (10, 5)):
        with pytest.raises(ValueError):
            PulseWatch(stalled_after=stalled, slow_after=slow)
