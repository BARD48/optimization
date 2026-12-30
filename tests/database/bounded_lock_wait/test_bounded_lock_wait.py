import threading
import time

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import SchemaBusy, change_schema  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.bounded_lock_wait import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]

ADD = ["ALTER TABLE item ADD COLUMN extra integer DEFAULT 7"]


@pytest.fixture
def db():
    with scratch(statement_seconds=10) as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE item AS SELECT 1 AS id")
        yield place
        assert place.none_left()


def columns(connection):
    return [c.name for c in connection.execute("SELECT * FROM item").description]


def wait_until_it_queues(watch, connection):
    deadline = time.monotonic() + 10
    while not watch.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid = %s AND NOT granted)",
        (connection.info.backend_pid,),
    ).fetchone()[0]:
        assert time.monotonic() < deadline, "it never asked for its lock"


def in_background(function, *arguments, **options):
    result = []

    def run():
        try:
            result.append(function(*arguments, **options))
        except Exception as error:
            result.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    return thread, result


def test_a_change_is_applied_once(db):
    with db.connect() as connection:
        assert change_schema(connection, "extra", ADD) is True
        assert columns(connection) == ["id", "extra"]
        assert change_schema(connection, "extra", ADD) is False
        assert change_schema(connection, "more", ["ALTER TABLE item DROP COLUMN extra"]) is True
        assert columns(connection) == ["id"]


def test_readers_go_on_while_a_long_query_keeps_the_change_away(db):
    with db.connect() as long, db.connect() as migrator, db.connect() as reader:
        reader.execute("SET statement_timeout = '1s'")
        steps_back = []

        def sleep(seconds):
            steps_back.append(seconds)
            # The change has given up its place, so nobody queues behind it.
            assert reader.execute("SELECT count(*) FROM item").fetchone() == (1,)
            if len(steps_back) == 3:
                long.commit()

        long.autocommit = False
        long.execute("SELECT * FROM item")
        assert change_schema(migrator, "extra", ADD, lock_seconds=0.02, sleep=sleep) is True
        assert len(steps_back) == 3
        assert columns(reader) == ["id", "extra"]


def test_a_reader_that_queues_behind_the_change_waits_only_for_its_time_limit(db):
    with (
        db.connect(autocommit=False) as long,
        db.connect() as migrator,
        db.connect() as reader,
        db.connect() as watch,
    ):
        reader.execute("SET statement_timeout = '3s'")
        long.execute("SELECT * FROM item")

        # The usual way: the reader does not get through as long as the long query runs.
        thread, result = in_background(baseline.alter, migrator, ADD)
        wait_until_it_queues(watch, migrator)
        with watch.transaction():
            watch.execute("SET LOCAL lock_timeout = '50ms'")
            with pytest.raises(psycopg.errors.LockNotAvailable), watch.transaction():
                watch.execute("SELECT * FROM item")
        long.commit()
        thread.join(10)
        assert result == [None]

        long.execute("SELECT * FROM item")
        released = threading.Event()
        thread, result = in_background(
            change_schema,
            migrator,
            "drop",
            ["ALTER TABLE item DROP COLUMN extra"],
            lock_seconds=0.3,
            sleep=lambda _: released.wait(10),
        )
        wait_until_it_queues(watch, migrator)
        reader.execute("SELECT * FROM item")  # comes back although `long` never ended
        long.commit()
        released.set()
        thread.join(10)
        assert result == [True]


def test_it_gives_up_after_the_last_attempt_and_can_be_run_again(db):
    with db.connect(autocommit=False) as long, db.connect() as migrator:
        long.execute("SELECT * FROM item")
        pauses = []
        with pytest.raises(SchemaBusy, match="extra: no lock in 5 attempts"):
            change_schema(
                migrator,
                "extra",
                ADD,
                lock_seconds=0.01,
                attempts=5,
                first_pause=1,
                longest_pause=3,
                sleep=pauses.append,
                chance=lambda: 0.0,
            )
        assert pauses == [0.5, 1, 1.5, 1.5]
        long.commit()
        assert columns(migrator) == ["id"]
        assert change_schema(migrator, "extra", ADD) is True


def test_the_pause_is_partly_random_and_never_longer_than_said(db):
    with db.connect(autocommit=False) as long, db.connect() as migrator:
        long.execute("SELECT * FROM item")
        for chance, expected in ((0.0, 0.5), (1.0, 1.0)):
            pauses = []
            with pytest.raises(SchemaBusy):
                change_schema(
                    migrator,
                    "extra",
                    ADD,
                    lock_seconds=0.01,
                    attempts=2,
                    first_pause=1,
                    sleep=pauses.append,
                    chance=lambda chance=chance: chance,
                )
            assert pauses == [expected]


def test_a_change_that_fails_half_way_leaves_nothing_and_is_not_remembered(db):
    with db.connect() as connection:
        with pytest.raises(psycopg.errors.UndefinedTable):
            change_schema(connection, "extra", [*ADD, "ALTER TABLE nothing ADD COLUMN x integer"])
        assert columns(connection) == ["id"]
        assert change_schema(connection, "extra", ADD) is True


def test_of_several_processes_one_applies_the_change(db):
    together = threading.Barrier(5)
    connections = [db.connect() for _ in range(5)]

    def migrate(connection):
        together.wait(10)
        return change_schema(connection, "extra", ADD, first_pause=0.002, attempts=1000)

    running = [in_background(migrate, connection) for connection in connections]
    for thread, _ in running:
        thread.join(15)
        assert not thread.is_alive()
    assert sorted(result[0] for _, result in running) == [False] * 4 + [True]
    assert columns(connections[0]) == ["id", "extra"]
    for connection in connections:
        connection.close()


def test_the_sessions_own_time_limit_is_kept(db):
    with db.connect() as connection:
        connection.execute("SET lock_timeout = '7s'")
        change_schema(connection, "extra", ADD, ledger="other_ledger")
        assert connection.execute("SHOW lock_timeout").fetchone() == ("7s",)
        assert connection.execute("SELECT name FROM other_ledger").fetchall() == [("extra",)]


def test_wrong_use_is_refused(db):
    with db.connect() as connection:
        with connection.transaction(), pytest.raises(ValueError, match="its own transaction"):
            change_schema(connection, "extra", ADD)
        for options in (
            {"lock_seconds": 0},
            {"attempts": 0},
            {"first_pause": 9, "longest_pause": 1},
        ):
            with pytest.raises(ValueError, match="must be positive"):
                change_schema(connection, "extra", ADD, **options)
