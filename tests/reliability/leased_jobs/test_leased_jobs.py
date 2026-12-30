import subprocess
import sys
import threading

import pytest

from velopt.reliability.leased_jobs import JobStore, LeaseLost
from velopt.reliability.leased_jobs.benchmark import SUITE


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(clock):
    with JobStore(":memory:", lease=60, clock=clock) as opened:
        yield opened


def test_jobs_are_lent_in_order_and_finished_with_a_result(store):
    ids = [store.put({"n": n}) for n in range(3)]
    assert store.status(ids[0]).state == "ready"
    jobs = [store.take() for _ in range(3)]
    assert [job.payload["n"] for job in jobs] == [0, 1, 2] and store.take() is None
    assert store.status(ids[1]).state == "running"
    store.finish(jobs[1], {"answer": [1, None]})
    status = store.status(ids[1])
    assert (status.state, status.result, status.error) == ("done", {"answer": [1, None]}, None)
    with pytest.raises(KeyError):
        store.status(99)


def test_a_delayed_job_waits(store, clock):
    store.put("later", delay=10)
    store.put("now")
    assert store.take().payload == "now" and store.take() is None
    clock.now += 10
    assert store.take().payload == "later"


def test_a_job_comes_back_after_its_lease_and_the_late_worker_is_refused(store, clock):
    number = store.put("work")
    first = store.take()
    clock.now += 59.9
    assert store.take() is None
    clock.now += 0.1
    second = store.take()
    assert (second.id, second.stalls, second.failures) == (number, 1, 0)
    for late in (
        lambda: store.finish(first, "late"),
        lambda: store.fail(first, "late"),
        lambda: store.heartbeat(first),
    ):
        with pytest.raises(LeaseLost, match="not yours"):
            late()
    assert store.status(number).state == "running"
    store.finish(second, "good")
    with pytest.raises(LeaseLost):
        store.finish(second, "again")
    assert store.status(number).result == "good"


def test_a_heartbeat_keeps_the_job(store, clock):
    store.put("long work")
    job = store.take()
    for _ in range(5):
        clock.now += 50
        store.heartbeat(job)
        assert store.take() is None
    store.finish(job)
    assert store.status(job.id).stalls == 0


def test_an_expired_lease_nobody_took_can_still_be_finished(store, clock):
    store.put("slow")
    job = store.take()
    clock.now += 1000
    store.finish(job, "done after all")
    assert store.take() is None and store.status(job.id).state == "done"


def test_failures_rest_longer_each_time_and_end(clock):
    with JobStore(
        ":memory:", max_failures=5, backoff=2, max_backoff=10, clock=clock, max_stalls=1
    ) as store:
        number = store.put("bad luck")
        rests = []
        while store.status(number).state == "ready":
            start = clock.now
            while (job := store.take()) is None:
                clock.now += 1
            rests.append(clock.now - start)
            store.fail(job, f"try {len(rests)}")
        assert rests == [0, 2, 4, 8, 10]
        status = store.status(number)
        # Five failures and no stall: a limit of one stall did not matter.
        assert (status.state, status.failures, status.stalls) == ("failed", 5, 0)
        assert status.error == "try 5"
        clock.now += 1e6
        assert store.take() is None


def test_a_permanent_failure_is_not_tried_again(store, clock):
    number = store.put("not a file")
    store.fail(store.take(), "unreadable", permanent=True)
    clock.now += 1e6
    assert store.take() is None
    status = store.status(number)
    assert (status.state, status.failures, status.error) == ("failed", 1, "unreadable")


def test_a_job_that_kills_its_workers_ends_apart_from_failures(store, clock):
    number = store.put("poison")
    for stalls in range(3):
        job = store.take()
        assert (job.stalls, job.failures) == (stalls, 0)
        clock.now += 61
    assert store.take() is None
    status = store.status(number)
    assert (status.state, status.stalls, status.failures) == ("failed", 3, 0)
    assert "stopped answering" in status.error


def test_purge_deletes_only_what_ended_long_ago(store, clock):
    done, failed, waiting = store.put(1), store.put(2), store.put(3, delay=1e9)
    store.finish(store.take())
    store.fail(store.take(), "no", permanent=True)
    clock.now += 100
    recent = store.put(4)
    store.finish(store.take())
    assert store.purge(50) == 2
    for number in (done, failed):
        with pytest.raises(KeyError):
            store.status(number)
    assert store.status(recent).state == "done" and store.status(waiting).state == "ready"
    assert store.put("new") > recent  # an id is never used twice


def test_what_json_cannot_hold_is_refused_before_anything_changes(store):
    with pytest.raises(TypeError):
        store.put(object())
    assert store.take() is None
    store.put(1)
    job = store.take()
    with pytest.raises(TypeError):
        store.finish(job, object())
    store.finish(job)


def test_the_file_keeps_jobs_and_loans_over_a_restart(tmp_path, clock):
    path = tmp_path / "jobs.db"
    with JobStore(path, clock=clock) as store:
        store.put("a")
        store.put("b")
        job = store.take()
    with JobStore(path, clock=clock) as store:
        assert store.take().payload == "b"
        store.finish(job, "over the restart")
        assert store.status(job.id).result == "over the restart"


def test_a_killed_worker_loses_nothing(tmp_path, clock):
    path = tmp_path / "jobs.db"
    with JobStore(path, lease=60, clock=clock) as store:
        store.put("precious")
        code = (
            "import sys\n"
            "from velopt.reliability.leased_jobs import JobStore\n"
            "store = JobStore(sys.argv[1], lease=60, clock=lambda: 1000.0)\n"
            "print(store.take().payload, flush=True)\n"
            "sys.stdin.read()\n"
        )
        worker = subprocess.Popen(
            [sys.executable, "-c", code, str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        with worker:
            try:
                assert worker.stdout.readline().strip() == "precious"
                assert store.take() is None
            finally:
                worker.kill()
        assert store.take() is None  # dead, but its loan is still running
        clock.now += 60
        job = store.take()
        assert (job.payload, job.stalls) == ("precious", 1)
        store.finish(job)


def test_several_stores_empty_one_file_without_doing_a_job_twice(tmp_path):
    path, done, errors = tmp_path / "jobs.db", [], []
    barrier = threading.Barrier(4, timeout=5)

    def work(number):
        try:
            barrier.wait()  # all of them create the file at the same moment
            with JobStore(path) as store:
                for value in range(5):
                    store.put([number, value])
                barrier.wait()
                while job := store.take():
                    done.append(tuple(job.payload))
                    store.finish(job)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(number,), daemon=True) for number in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert errors == []
    assert sorted(done) == [(number, value) for number in range(4) for value in range(5)]


def test_an_error_inside_an_operation_changes_nothing(store):
    store.put(1)
    with pytest.raises(ZeroDivisionError), store._transaction() as db:
        db.execute("DELETE FROM jobs")
        1 / 0  # noqa: B018
    assert store.take().payload == 1


@pytest.mark.parametrize(
    "options",
    [
        {"lease": 0},
        {"max_failures": 0},
        {"max_stalls": 0},
        {"backoff": -1},
        {"backoff": 5, "max_backoff": 4},
    ],
)
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        JobStore(":memory:", **options)


def test_the_benchmark_shows_jobs_the_queue_in_memory_loses():
    jobs = SUITE.datasets["small"]()
    memory, durable = (variant.run(jobs) for variant in SUITE.variants)
    assert SUITE.equivalent(memory, durable)
    assert len(memory.results) < len(durable.results) == durable.jobs
