import subprocess
import sys
import threading

import pytest

from velopt.reliability.own_lease_recovery import NotHeld, OwnedJobs, Superseded, WorkerIdentity
from velopt.reliability.own_lease_recovery.benchmark import SUITE


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def jobs(clock):
    with OwnedJobs(":memory:", lease=60, max_attempts=3, clock=clock) as opened:
        yield opened


def test_a_restarted_worker_gets_its_jobs_back_without_waiting(jobs):
    ids = [jobs.put(n) for n in range(3)]
    first, freed = jobs.start("w")
    assert (first, freed) == (WorkerIdentity("w", 1), 0)
    held = [jobs.take(first) for _ in range(3)]
    assert [job.id for job in held] == ids and jobs.take(first) is None
    jobs.finish(held[1], "done before")
    second, freed = jobs.start("w")
    assert (second.incarnation, freed) == (2, 2)
    again = [jobs.take(second) for _ in range(2)]
    assert [(job.id, job.payload, job.attempts) for job in again] == [
        (ids[0], 0, 2),
        (ids[2], 2, 2),
    ]
    assert jobs.state(ids[1]) == ("done", 1, "done before")


def test_other_workers_are_not_touched(jobs, clock):
    jobs.put("mine")
    jobs.put("theirs")
    mine, _ = jobs.start("w-1")
    theirs, _ = jobs.start("w-10")  # a name that begins like the other
    jobs.take(mine)
    held = jobs.take(theirs)
    again, freed = jobs.start("w-1")
    assert freed == 1 and jobs.take(again).payload == "mine" and jobs.take(again) is None
    jobs.heartbeat(held)
    jobs.finish(held, "fine")
    # A stranger's job still comes back when its lease is over, and only then.
    jobs.put("silent")
    jobs.take(theirs)
    clock.now += 59
    jobs.start("w-1")
    assert jobs.state(3)[0] == "running"


def test_every_write_of_the_former_life_is_refused(jobs):
    number = jobs.put("x")
    old, _ = jobs.start("w")
    job = jobs.take(old)
    new, _ = jobs.start("w")
    for late in (
        lambda: jobs.finish(job, "late"),
        lambda: jobs.heartbeat(job),
        lambda: jobs.give_back(job),
        lambda: jobs.take(old),
    ):
        with pytest.raises(Superseded, match="life 1 is over"):
            late()
        assert jobs.state(number) == ("ready", 1, None)
    current = jobs.take(new)
    with pytest.raises(Superseded):
        jobs.finish(job, "late")
    jobs.finish(current, "good")
    assert jobs.state(number) == ("done", 2, "good")


def test_of_two_processes_with_one_name_the_older_loses(jobs):
    for n in range(4):
        jobs.put(n)
    older, _ = jobs.start("twin")
    held = jobs.take(older)
    newer, freed = jobs.start("twin")
    assert freed == 1
    with pytest.raises(Superseded):
        jobs.take(older)
    done = []
    while job := jobs.take(newer):
        jobs.finish(job)
        done.append(job.payload)
    assert done == [0, 1, 2, 3]
    with pytest.raises(Superseded):
        jobs.finish(held)


def test_attempts_are_counted_over_all_lives_and_end_a_deadly_job(jobs):
    number = jobs.put("deadly")
    for attempt in (1, 2, 3):
        worker, _ = jobs.start("w")
        assert jobs.take(worker).attempts == attempt
    worker, freed = jobs.start("w")
    assert freed == 1 and jobs.take(worker) is None
    assert jobs.state(number) == ("failed", 3, None)


def test_a_silent_worker_loses_its_job_at_the_end_of_the_lease(jobs, clock):
    number = jobs.put("x")
    slow, _ = jobs.start("slow")
    other, _ = jobs.start("other")
    job = jobs.take(slow)
    clock.now += 40
    jobs.heartbeat(job)
    clock.now += 59
    assert jobs.take(other) is None
    clock.now += 1
    taken = jobs.take(other)
    assert (taken.id, taken.attempts) == (number, 2)
    # Its identity is still good, the loan is not.
    with pytest.raises(NotHeld):
        jobs.finish(job, "late")
    assert jobs.take(slow) is None
    jobs.finish(taken, "good")
    with pytest.raises(NotHeld):
        jobs.finish(taken, "twice")


def test_a_second_loan_to_the_same_life_does_not_accept_the_first(jobs, clock):
    jobs.put("x")
    worker, _ = jobs.start("w")
    first = jobs.take(worker)
    clock.now += 60
    second = jobs.take(worker)
    assert (first.id, second.attempts) == (second.id, 2)
    with pytest.raises(NotHeld):
        jobs.finish(first, "old")
    jobs.finish(second, "new")


def test_a_job_can_be_given_back(jobs):
    number = jobs.put("x")
    worker, _ = jobs.start("w")
    jobs.give_back(jobs.take(worker))
    assert jobs.state(number) == ("ready", 1, None)
    assert jobs.take(worker).attempts == 2


def test_a_clock_that_was_set_back_does_not_matter_to_a_restart(jobs, clock):
    jobs.put("x")
    worker, _ = jobs.start("w")
    jobs.take(worker)
    clock.now -= 1e6
    worker, freed = jobs.start("w")
    assert freed == 1 and jobs.take(worker).payload == "x"


def test_an_unknown_identity_is_refused(jobs):
    jobs.put("x")
    with pytest.raises(Superseded):
        jobs.take(WorkerIdentity("never started", 1))
    with pytest.raises(KeyError):
        jobs.state(99)


@pytest.mark.parametrize("options", [{"lease": 0}, {"max_attempts": 0}])
def test_wrong_arguments(options):
    with pytest.raises(ValueError, match="lease"):
        OwnedJobs(":memory:", **options)
    with OwnedJobs(":memory:") as jobs:
        with pytest.raises(ValueError, match="name"):
            jobs.start("")
        with pytest.raises(TypeError):
            jobs.put(object())


def test_a_killed_process_finds_its_job_again(tmp_path):
    path = tmp_path / "jobs.db"
    code = (
        "import os, sys\n"
        "from velopt.reliability.own_lease_recovery import OwnedJobs\n"
        "jobs = OwnedJobs(sys.argv[1], lease=1e6)\n"
        "worker, freed = jobs.start('w')\n"
        "print(worker.incarnation, freed, jobs.take(worker).attempts, flush=True)\n"
        "os._exit(9)\n"
    )
    with OwnedJobs(path) as jobs:
        jobs.put("precious")
        lives = [
            subprocess.run(
                [sys.executable, "-c", code, str(path)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            ).stdout.split()
            for _ in range(2)
        ]
        assert lives == [["1", "0", "1"], ["2", "1", "2"]]
        worker, freed = jobs.start("w")
        assert freed == 1
        jobs.finish(jobs.take(worker), "at last")
        assert jobs.state(1) == ("done", 3, "at last")


def test_simultaneous_starts_get_different_numbers(tmp_path):
    path, numbers, barrier = tmp_path / "jobs.db", [], threading.Barrier(4, timeout=5)
    OwnedJobs(path).close()

    def begin():
        with OwnedJobs(path) as jobs:
            barrier.wait()
            for _ in range(5):
                numbers.append(jobs.start("w")[0].incarnation)

    threads = [threading.Thread(target=begin, daemon=True) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert sorted(numbers) == list(range(1, 21))


def test_the_benchmark_shows_no_waiting():
    load = SUITE.datasets["small"]()
    expected, result = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result)
    assert expected.waited > 0 and result.waited == 0
