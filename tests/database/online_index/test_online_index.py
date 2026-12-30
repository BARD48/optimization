import threading
import time

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import ensure_index  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.online_index import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch(statement_seconds=15) as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE item (id bigint, title text, tags text[])")
            connection.execute(
                "INSERT INTO item SELECT n / 2, 'T' || n FROM generate_series(0, 199) n"
            )
        yield place
        assert place.none_left()


def indexes(connection):
    return dict(
        connection.execute(
            "SELECT c.relname, (indisvalid, split_part(pg_get_indexdef(indexrelid), ' USING ', 2))"
            "::text FROM pg_index JOIN pg_class c ON c.oid = indexrelid"
            " WHERE indrelid = 'item'::regclass"
        ).fetchall()
    )


class Background:
    """Runs a function in a thread and knows when the server makes it wait."""

    def __init__(self, function, connection, *arguments, **options):
        self.connection, self.result = connection, []

        def run():
            try:
                self.result.append(function(connection, *arguments, **options))
            except Exception as error:
                self.result.append(error)

        self.thread = threading.Thread(target=run)
        self.thread.start()

    def wait_until_it_waits(self, watch):
        deadline = time.monotonic() + 10
        while not watch.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid = %s AND NOT granted)",
            (self.connection.info.backend_pid,),
        ).fetchone()[0]:
            assert time.monotonic() < deadline, self.result

    def end(self):
        self.thread.join(15)
        assert not self.thread.is_alive()
        return self.result[0]


def test_it_is_built_once_and_found_afterwards(db):
    with db.connect() as connection:
        assert ensure_index(connection, "item", "find", "(lower(title)) WHERE id > 3") == "built"
        assert list(indexes(connection)) == ["find"]
        # Another spelling of the same thing is the same thing.
        same = "USING btree (LOWER( title ))   where (id>3)"
        assert ensure_index(connection, "item", "find", same) == "present"


def test_writers_go_on_during_the_build_and_a_second_caller_returns_at_once(db):
    with (
        db.connect(autocommit=False) as slow,
        db.connect() as builder,
        db.connect() as other,
    ):
        other.execute("SET lock_timeout = '1s'")
        slow.execute("INSERT INTO item VALUES (1000, 'slow')")  # not committed: builds must wait
        build = Background(ensure_index, builder, "item", "find", "(title)")
        build.wait_until_it_waits(other)
        other.execute("INSERT INTO item VALUES (1001, 'meanwhile')")
        assert ensure_index(other, "item", "find", "(title)") == "busy"
        slow.commit()
        assert build.end() == "built"
        assert indexes(other) == {"find": '(t,"btree (title)")'}
        other.execute("SET enable_seqscan = off")
        for title in ("slow", "meanwhile"):  # the index knows rows written during its build
            query = "SELECT count(*) FROM item WHERE title = %s"
            assert other.execute(query, (title,)).fetchone() == (1,)

        # The usual way keeps the writer out.
        slow.execute("INSERT INTO item VALUES (1002, 'slow')")
        build = Background(baseline.create_index, builder, "item", "usual", "(title)")
        build.wait_until_it_waits(other)
        other.execute("SET lock_timeout = '50ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            other.execute("INSERT INTO item VALUES (1003, 'kept out')")
        slow.commit()
        assert build.end() is None


def test_of_several_callers_one_builds(db):
    connections = [db.connect() for _ in range(3)]
    together = threading.Barrier(3)

    def start(connection):
        together.wait(10)
        return ensure_index(connection, "item", "find", "(title)")

    results = [run.end() for run in [Background(start, c) for c in connections]]
    assert results.count("built") == 1
    assert set(results) <= {"built", "busy", "present"}
    assert ensure_index(connections[0], "item", "find", "(title)") == "present"
    assert list(indexes(connections[0])) == ["find"]
    for connection in connections:
        connection.close()


def test_a_new_definition_is_built_beside_the_old_index(db):
    with (
        db.connect(autocommit=False) as slow,
        db.connect() as builder,
        db.connect() as watch,
    ):
        assert ensure_index(builder, "item", "find", "(title)") == "built"
        slow.execute("INSERT INTO item VALUES (1000, 'slow')")
        build = Background(ensure_index, builder, "item", "find", "(title, id)")
        build.wait_until_it_waits(watch)
        during = indexes(watch)
        assert during["find"] == '(t,"btree (title)")'  # still there, still valid
        slow.commit()
        assert build.end() == "replaced"
        assert indexes(watch) == {"find": '(t,"btree (title, id)")'}
        assert ensure_index(builder, "item", "find", "(title, id)") == "present"


def test_becoming_unique_is_a_change_too(db):
    with db.connect() as connection:
        connection.execute("DELETE FROM item a USING item b WHERE a.id = b.id AND a.ctid > b.ctid")
        assert ensure_index(connection, "item", "find", "(id)") == "built"
        assert ensure_index(connection, "item", "find", "(id)", unique=True) == "replaced"
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute("INSERT INTO item VALUES (5, 'again')")


def test_an_invalid_index_is_rebuilt(db):
    with db.connect() as connection:
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute("CREATE UNIQUE INDEX CONCURRENTLY find ON item (id)")
        assert indexes(connection)["find"].startswith("(f,")
        baseline.create_index(connection, "item", "find", "(id)", unique=True)
        assert indexes(connection)["find"].startswith("(f,")  # the usual way is content with it
        assert ensure_index(connection, "item", "find", "(id)") == "rebuilt"
        assert indexes(connection) == {"find": '(t,"btree (id)")'}


def test_a_build_that_fails_leaves_nothing_behind(db):
    with db.connect() as connection:
        with pytest.raises(psycopg.errors.UniqueViolation):
            ensure_index(connection, "item", "find", "(id)", unique=True)
        assert indexes(connection) == {}
        assert ensure_index(connection, "item", "find", "(id)") == "built"
        with pytest.raises(psycopg.errors.UniqueViolation):
            ensure_index(connection, "item", "find", "(id)", unique=True)
        assert indexes(connection) == {"find": '(t,"btree (id)")'}  # the old one still serves
        locks = "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND pid = %s"
        assert connection.execute(locks, (connection.info.backend_pid,)).fetchone() == (0,)


def test_what_a_crash_left_behind_is_removed(db):
    with db.connect() as connection:
        # A crash before the swap leaves the first kind, one after it the second.
        for leftover in ("find__new", "find__old"):
            ensure_index(connection, "item", "find", "(title)")
            connection.execute(f"CREATE INDEX {leftover} ON item (id)")
            assert ensure_index(connection, "item", "find", "(title)") == "present"
            assert list(indexes(connection)) == ["find"]


def test_an_index_that_is_not_ours_to_change_is_left_alone(db):
    with db.connect() as connection:
        connection.execute("CREATE TABLE other (id bigint CONSTRAINT other_key PRIMARY KEY)")
        with pytest.raises(ValueError, match="another table"):
            ensure_index(connection, "item", "other_key", "(id)")
        assert ensure_index(connection, "other", "other_key", "(id)", unique=True) == "present"
        with pytest.raises(ValueError, match="constraint"):
            ensure_index(connection, "other", "other_key", "(id DESC)", unique=True)


def test_other_kinds_of_index_and_odd_names(db):
    with db.connect() as connection:
        connection.execute('CREATE TABLE "Odd ""table" (tags text[])')
        for _ in range(2):
            outcome = ensure_index(connection, 'Odd "table', 'Odd "index', "USING gin (tags)")
        assert outcome == "present"
        schema = connection.execute("SELECT current_schema()").fetchone()[0]
        connection.execute("SET search_path = pg_catalog")
        assert ensure_index(connection, f"{schema}.item", "find", "(title)") == "built"
        assert ensure_index(connection, f"{schema}.item", "find", "(id)") == "replaced"


def test_wrong_use_is_refused(db):
    with db.connect() as connection:
        with connection.transaction(), pytest.raises(ValueError, match="autocommit"):
            ensure_index(connection, "item", "find", "(id)")
        with pytest.raises(ValueError, match="no table nothing"):
            ensure_index(connection, "nothing", "find", "(id)")
        for name in ("", "x" * 59):
            with pytest.raises(ValueError, match="1 to 58 bytes"):
                ensure_index(connection, "item", name, "(id)")
        with pytest.raises(psycopg.errors.UndefinedColumn):
            ensure_index(connection, "item", "find", "(nothing)")
        assert indexes(connection) == {}
    with db.connect(autocommit=False) as connection, pytest.raises(ValueError, match="autocommit"):
        ensure_index(connection, "item", "find", "(id)")
