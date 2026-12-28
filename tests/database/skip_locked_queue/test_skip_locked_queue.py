import threading
import time

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import claim, create_queue, finish_job  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.skip_locked_queue import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch(statement_seconds=10) as place:
        with place.connect() as connection:
            create_queue(connection)
        yield place
        assert place.none_left()


def add(connection, *priorities):
    for priority in priorities:
        connection.execute("INSERT INTO job (payload, priority) VALUES ('p', %s)", (priority,))


def test_many_workers_take_every_job_exactly_once(db):
    taken, finished, errors = [], [], []
    with db.connect() as connection:
        connection.execute("INSERT INTO job (payload) SELECT n FROM generate_series(1, 200) n")
    together = threading.Barrier(8)

    def work(limit):
        try:
            with db.connect() as own:
                together.wait(10)
                while jobs := claim(own, limit=limit):
                    for job in jobs:
                        taken.append(job.id)
                        finished.append(finish_job(own, job))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(1 + n % 3,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert errors == []
    assert sorted(taken) == list(range(1, 201))
    assert all(finished)


def test_a_worker_passes_over_a_row_that_is_locked(db):
    with db.connect() as one, db.connect() as two:
        add(one, 9, 0, 0)
        two.execute("SET lock_timeout = '50ms'")
        with one.transaction():
            assert [job.id for job in claim(one)] == [1]
            with pytest.raises(psycopg.errors.LockNotAvailable):
                baseline.claim(two)
            assert [job.id for job in claim(two)] == [2]


def test_the_highest_priority_comes_first_then_the_oldest(db):
    with db.connect() as connection:
        add(connection, 1, 5, 1, 5, -3, 0)
        assert [job.id for job in claim(connection, limit=4)] == [2, 4, 1, 3]
        assert [claim(connection)[0].id for _ in range(2)] == [6, 5]
        assert claim(connection) == []


def test_never_more_than_the_limit_whatever_plan_the_server_chooses(db):
    with db.connect() as connection:
        connection.execute("INSERT INTO job (payload) SELECT n FROM generate_series(1, 50) n")
        for off in ("hashjoin", "mergejoin", "nestloop", "indexscan", "seqscan"):
            connection.execute(f"SET enable_{off} = off")
            assert len(claim(connection, limit=3)) == 3
            connection.execute(f"RESET enable_{off}")
        assert len(claim(connection, limit=1000)) == 50 - 15


def test_a_job_comes_back_after_its_lease_and_the_late_worker_is_told(db):
    with db.connect() as one, db.connect() as two:
        add(one, 0)
        (lost,) = claim(one, lease_seconds=600)
        assert claim(two) == []
        two.execute("UPDATE job SET lease_until = now() - interval '1 second'")  # time passes
        (again,) = claim(two)
        assert (again.id, again.attempt) == (lost.id, 2)
        assert not finish_job(one, lost)
        assert finish_job(two, again)
        assert not finish_job(two, again)  # only once
        assert claim(one) == []


def test_a_late_worker_may_still_finish_when_nobody_else_took_the_job(db):
    with db.connect() as connection:
        add(connection, 0)
        (job,) = claim(connection)
        connection.execute("UPDATE job SET lease_until = now() - interval '1 second'")
        assert finish_job(connection, job)
        assert claim(connection) == []


def test_a_worker_that_dies_during_its_claim_leaves_the_job_free(db):
    with db.connect() as other:
        add(other, 0)
        dying = db.connect(autocommit=False)
        assert len(claim(dying)) == 1
        assert claim(other) == []
        dying.close()  # without a commit
        deadline = time.monotonic() + 10
        while not (jobs := claim(other)):  # the server needs a moment to end the session
            assert time.monotonic() < deadline
        assert jobs[0].attempt == 1


def test_the_result_of_the_job_and_its_end_are_one_transaction(db):
    with db.connect() as connection:
        connection.execute("CREATE TABLE result (job bigint)")
        add(connection, 0)
        (job,) = claim(connection)
        connection.execute("UPDATE job SET lease_until = now() - interval '1 second'")
        claim(connection)
        with connection.transaction():
            connection.execute("INSERT INTO result VALUES (%s)", (job.id,))
            if not finish_job(connection, job):
                raise psycopg.Rollback()
        assert connection.execute("SELECT count(*) FROM result").fetchone() == (0,)


def test_the_claim_uses_the_index_of_open_jobs(db):
    from velopt.database.skip_locked_queue.optimized import _CLAIM, _text

    with db.connect() as connection:
        connection.execute(
            "INSERT INTO job (payload, done_at) SELECT n, now() FROM generate_series(1, 5000) n"
        )
        add(connection, 0)
        connection.execute("ANALYZE job")
        plan = connection.execute(
            "EXPLAIN " + _text(_CLAIM, "job").as_string(connection), (1, 60)
        ).fetchall()
        assert any("job_priority_id_idx" in line for (line,) in plan)


def test_another_table_name_is_quoted(db):
    with db.connect() as connection:
        name = 'odd "name"; --'
        create_queue(connection, name)
        assert claim(connection, table=name) == []


@pytest.mark.parametrize("options", [{"limit": 0}, {"lease_seconds": 0}])
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        claim(None, **options)
