import random
import sqlite3
import threading
from collections import Counter
from contextlib import closing

import pytest

from velopt.database.eligible_claim import (
    ResourceJob,
    baseline,
    claim_if_free,
    create_resource_queue,
    end_resource_job,
)


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("PRAGMA foreign_keys = 1")
        create_resource_queue(opened)
        yield opened


def add(connection, capacities=None, jobs=()):
    with connection:
        connection.executemany(
            "INSERT INTO shared_resource VALUES (?, ?)", (capacities or {}).items()
        )
        connection.executemany(
            "INSERT INTO resource_job (resource_name, payload) VALUES (?, ?)",
            ((name, f"for {name}") for name in jobs),
        )


def resize(connection, name, capacity):
    with connection:
        connection.execute(
            "UPDATE shared_resource SET capacity = ? WHERE name = ?", (capacity, name)
        )


def attempts(connection):
    return [n for (n,) in connection.execute("SELECT attempts FROM resource_job ORDER BY id")]


def test_empty_full_and_closed(connection):
    assert claim_if_free(connection) is None
    add(connection, {"a": 0, "b": 1})
    assert claim_if_free(connection) is None
    add(connection, jobs="aab")
    assert claim_if_free(connection) == ResourceJob(3, "b", "for b", 1)
    assert claim_if_free(connection) is None
    assert attempts(connection) == [0, 0, 1]
    assert not connection.in_transaction


def test_a_reopened_resource_is_served_by_age_and_no_attempt_is_lost(connection):
    add(connection, {"a": 1, "b": 5}, "aaabb")
    first = claim_if_free(connection)
    assert first == ResourceJob(1, "a", "for a", 1)
    assert [claim_if_free(connection).id for _ in range(2)] == [4, 5]
    assert claim_if_free(connection) is None
    assert end_resource_job(connection, first)
    assert claim_if_free(connection) == ResourceJob(2, "a", "for a", 1)
    resize(connection, "a", 2)
    assert claim_if_free(connection) == ResourceJob(3, "a", "for a", 1)
    assert attempts(connection) == [1, 1, 1, 1, 1]


def test_a_capacity_below_the_running_jobs_stops_new_ones_only(connection):
    add(connection, {"a": 2}, "aaa")
    running = [claim_if_free(connection), claim_if_free(connection)]
    resize(connection, "a", 1)
    assert end_resource_job(connection, running[0])
    assert claim_if_free(connection) is None
    assert end_resource_job(connection, running[1])
    assert claim_if_free(connection).id == 3


@pytest.mark.parametrize("seed", range(4))
def test_it_starts_the_same_jobs_as_claiming_and_giving_back(seed):
    pick = random.Random(seed)
    with (
        closing(sqlite3.connect(":memory:")) as one,
        closing(sqlite3.connect(":memory:")) as two,
    ):
        for connection in (one, two):
            create_resource_queue(connection)
            add(connection, {"a": 0, "b": 1, "c": 2})
        running = []
        for _ in range(150):
            action, name, capacity = pick.random(), pick.choice("abc"), pick.randrange(3)
            many = pick.choices("abc", k=2)
            if action < 0.35:
                for connection in (one, two):
                    add(connection, jobs=many)
            elif action < 0.45:
                for connection in (one, two):
                    resize(connection, name, capacity)
            elif action < 0.65 and running:
                ours, usual = running.pop(pick.randrange(len(running)))
                again = pick.random() < 0.3
                assert end_resource_job(one, ours, again=again)
                assert end_resource_job(two, usual, again=again)
            else:
                ours, usual = claim_if_free(one), baseline.claim_then_look(two)
                assert (ours and ours.id) == (usual and usual.id)
                if ours:
                    running.append((ours, usual))
        assert sum(attempts(one)) < sum(attempts(two))


def test_threads_never_exceed_a_capacity(tmp_path):
    path = tmp_path / "queue.db"
    capacities = {"a": 1, "b": 3}
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = OFF")
        create_resource_queue(connection)
        add(connection, capacities, "ab" * 40)
    lock, inside, most, done, errors = threading.Lock(), Counter(), Counter(), [], []
    ended = threading.Condition(lock)

    def work():
        try:
            with closing(sqlite3.connect(path, timeout=20)) as mine:
                while True:
                    job = claim_if_free(mine)
                    with lock:
                        if job is None:
                            if len(done) == 80:
                                return
                            ended.wait(0.05)  # everything is full; look again soon
                            continue
                        inside[job.resource] += 1
                        most[job.resource] = max(most[job.resource], inside[job.resource])
                    with lock:  # before the place is given back, so the count is never too high
                        inside[job.resource] -= 1
                        done.append(job.id)
                    assert end_resource_job(mine, job)
                    with lock:
                        ended.notify_all()
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors
    assert sorted(done) == list(range(1, 81))
    assert most["a"] == 1 and most["b"] <= 3


def test_two_connections_cannot_take_the_same_last_place(tmp_path):
    path = tmp_path / "queue.db"
    with (
        closing(sqlite3.connect(path, timeout=0)) as one,
        closing(sqlite3.connect(path, timeout=0)) as two,
    ):
        create_resource_queue(one)
        add(one, {"a": 1}, "aa")
        one.execute("BEGIN IMMEDIATE")
        assert claim_if_free(one).id == 1
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            claim_if_free(two)  # it has to wait for the count to be final
        one.commit()
        assert claim_if_free(two) is None


def test_putting_back_and_a_stale_worker(connection):
    add(connection, {"a": 1}, "aa")
    stale = claim_if_free(connection)
    assert end_resource_job(connection, stale, again=True)
    fresh = claim_if_free(connection)
    assert fresh == ResourceJob(1, "a", "for a", 2)
    assert not end_resource_job(connection, stale)
    assert claim_if_free(connection) is None  # the place is still taken
    assert end_resource_job(connection, fresh)
    assert not end_resource_job(connection, fresh)


def test_inside_a_transaction_the_caller_decides(connection):
    add(connection, {"a": 1}, "a")
    connection.execute("BEGIN")
    assert claim_if_free(connection).id == 1
    connection.rollback()
    assert claim_if_free(connection) == ResourceJob(1, "a", "for a", 1)


def test_the_work_does_not_grow_with_the_jobs_that_cannot_start(connection):
    add(connection, {"a": 0, "b": 1000}, "bbb")

    def steps():
        ticks = []
        connection.set_progress_handler(lambda: ticks.append(1), 1)
        assert claim_if_free(connection)
        connection.set_progress_handler(None, 0)
        return len(ticks)

    before = steps()
    add(connection, jobs="a" * 3000 + "b")
    assert steps() < before + 50
