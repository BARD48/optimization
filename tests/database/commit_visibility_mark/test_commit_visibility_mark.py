import random
from dataclasses import asdict, replace

import pytest

psycopg = pytest.importorskip("psycopg")

from velopt.database import MarkUnusable, VisibilityMark, track_changes  # noqa: E402
from velopt.database._postgres import scratch, unavailable  # noqa: E402
from velopt.database.commit_visibility_mark import baseline  # noqa: E402

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(unavailable() is not None, reason=str(unavailable())),
]


@pytest.fixture
def db():
    with scratch() as place:
        with place.connect() as connection:
            connection.execute("CREATE TABLE item (id integer PRIMARY KEY, n integer)")
            connection.execute("INSERT INTO item SELECT n, 0 FROM generate_series(1, 5) n")
            track_changes(connection, "item")
        yield place
        assert place.none_left()


@pytest.fixture
def reader(db):
    with db.connect() as connection:
        yield connection


def ids(rows):
    return sorted(row[0] for row in rows)


def changed(mark, connection):
    return ids(mark.changed(connection, "item", ["id"]))


def test_a_writer_that_starts_first_and_commits_last_is_found(db, reader):
    baseline.number_changes(reader, "item")
    with db.connect(autocommit=False) as slow, db.connect() as quick:
        slow.execute("UPDATE item SET n = 1 WHERE id = 1")
        quick.execute("UPDATE item SET n = 2 WHERE id = 2")
        mark = VisibilityMark.take(reader)
        position = baseline.position(reader, "item")
        assert changed(mark, reader) == []  # it is not committed yet
        slow.commit()
        assert changed(mark, reader) == [1]
        assert baseline.changed_after(reader, "item", ["id"], position) == []  # missed for ever


def test_what_was_visible_is_not_reported_and_everything_later_is(reader):
    reader.execute("UPDATE item SET n = 1 WHERE id = 1")
    mark = VisibilityMark.take(reader)
    assert changed(mark, reader) == []
    reader.execute("UPDATE item SET n = 2 WHERE id = 2")
    reader.execute("INSERT INTO item (id) VALUES (9)")
    assert changed(mark, reader) == [2, 9]
    assert changed(mark, reader) == [2, 9]  # until another mark is used
    assert changed(VisibilityMark.take(reader), reader) == []


@pytest.mark.parametrize("seed", range(4))
def test_a_copy_that_follows_random_transactions_stays_right(db, reader, seed):
    pick = random.Random(seed)
    writers = [db.connect(autocommit=False) for _ in range(4)]
    mark = VisibilityMark.take(reader)
    copy = dict(reader.execute("SELECT id, n FROM item").fetchall())
    try:
        for step in range(150):
            number = pick.randrange(4)
            writer, row = writers[number], 100 + pick.randrange(10) * 4 + number
            match pick.randrange(8):
                case 0 | 1:
                    writer.commit()
                case 2:
                    writer.rollback()
                case 3:
                    with writer.transaction(force_rollback=pick.random() < 0.5):
                        writer.execute("UPDATE item SET n = %s WHERE id = %s", (-step, row))
                case 4 | 5:
                    following = VisibilityMark.take(reader)
                    copy.update(mark.changed(reader, "item", ["id", "n"]))
                    mark = following
                case _:
                    writer.execute(
                        "INSERT INTO item VALUES (%s, %s) ON CONFLICT (id) DO UPDATE"
                        " SET n = excluded.n",
                        (row, step),
                    )
        for writer in writers:
            writer.commit()
    finally:
        for writer in writers:
            writer.close()
    copy.update(mark.changed(reader, "item", ["id", "n"]))
    assert copy == dict(reader.execute("SELECT id, n FROM item").fetchall())


def test_own_writes_count_as_changed(reader):
    with reader.transaction():
        reader.execute("UPDATE item SET n = 1 WHERE id = 1")
        mark = VisibilityMark.take(reader)
        reader.execute("UPDATE item SET n = 1 WHERE id = 2")
        assert changed(mark, reader) == [1, 2]
    assert changed(mark, reader) == [1, 2]


@pytest.mark.parametrize("level", ["READ_COMMITTED", "REPEATABLE_READ", "SERIALIZABLE"])
def test_a_commit_between_the_mark_and_the_read(db, reader, level):
    with db.connect(autocommit=False) as other:
        other.isolation_level = getattr(psycopg.IsolationLevel, level)
        mark = VisibilityMark.take(other)
        reader.execute("UPDATE item SET n = 7 WHERE id = 3")
        seen = other.execute("SELECT n FROM item WHERE id = 3").fetchone()
        other.commit()
        assert seen == ((7,) if level == "READ_COMMITTED" else (0,))
        assert changed(mark, other) == [3]  # in both cases, so that it is never missed


def test_the_trigger_wins_over_a_value_that_is_written(reader):
    mark = VisibilityMark.take(reader)
    reader.execute("INSERT INTO item (id, changed_in) VALUES (7, '3')")
    reader.execute("UPDATE item SET changed_in = '3' WHERE id = 1")
    with reader.cursor() as cursor, cursor.copy("COPY item (id, n) FROM STDIN") as copy:
        copy.write_row((8, 0))
    assert changed(mark, reader) == [1, 7, 8]


def test_tracking_can_be_repeated_and_does_not_rewrite_the_table(reader):
    def file():
        return reader.execute("SELECT pg_relation_filenode('plain')").fetchone()

    reader.execute("CREATE TABLE plain AS SELECT 1 AS id")
    mark, before = VisibilityMark.take(reader), file()
    track_changes(reader, "plain")
    assert file() == before
    assert mark.changed(reader, "plain", ["id"]) == [(1,)]
    mark = VisibilityMark.take(reader)
    track_changes(reader, "plain")
    assert mark.changed(reader, "plain", ["id"]) == []


def test_names_with_a_schema(db, reader):
    reader.execute('CREATE TABLE "Odd ""name" ("a b" integer)')
    name = f'{db.name}.Odd "name'
    track_changes(reader, name)
    mark = VisibilityMark.take(reader)
    reader.execute('INSERT INTO "Odd ""name" VALUES (5)')
    assert mark.changed(reader, name, ["a b"]) == [(5,)]


def test_an_index_skips_what_is_older(reader):
    reader.execute("INSERT INTO item SELECT n, 0 FROM generate_series(100, 20000) n")
    reader.execute("CREATE INDEX by_change ON item (changed_in)")
    mark = VisibilityMark.take(reader)
    for n in range(100, 110):
        reader.execute("UPDATE item SET n = 1 WHERE id = %s", (n,))
    reader.execute("ANALYZE item")
    plan = reader.execute(
        "EXPLAIN SELECT id FROM item WHERE changed_in >= pg_snapshot_xmin(%(mark)s)"
        " AND NOT pg_visible_in_snapshot(changed_in, %(mark)s)",
        {"mark": mark.snapshot},
    ).fetchall()
    assert "by_change" in str(plan)
    assert changed(mark, reader) == list(range(100, 110))


def test_a_mark_is_plain_text_and_keeps_nothing_open(db, reader):
    mark = VisibilityMark.take(reader)
    assert all(isinstance(value, str) for value in asdict(mark).values())
    assert reader.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
    held = db.admin.execute(
        "SELECT backend_xmin FROM pg_stat_activity WHERE pid = %s", (reader.info.backend_pid,)
    )
    assert held.fetchone() == (None,)
    reader.execute("UPDATE item SET n = 1 WHERE id = 1")
    assert changed(VisibilityMark(**asdict(mark)), reader) == [1]


def test_marks_of_another_history_and_standby_servers_are_refused(reader):
    mark = VisibilityMark.take(reader)
    with pytest.raises(MarkUnusable, match="restored"):
        replace(mark, history=mark.history[:-1] + "F").changed(reader, "item", ["id"])

    class Standby:
        def execute(self, query):
            assert "pg_is_in_recovery" in query
            return self

        def fetchone(self):
            return (None, "5:5:")

    with pytest.raises(MarkUnusable, match="primary"):
        VisibilityMark.take(Standby())


def test_an_ordinary_user_may_use_it(db, reader):
    role = f"{db.name}_app"
    db.admin.execute(f"CREATE ROLE {role}")
    try:
        db.admin.execute(f"GRANT USAGE ON SCHEMA {db.name} TO {role}")
        db.admin.execute(f"GRANT SELECT, UPDATE ON {db.name}.item TO {role}")
        reader.execute(f"SET ROLE {role}")
        mark = VisibilityMark.take(reader)
        reader.execute("UPDATE item SET n = 1 WHERE id = 1")
        assert changed(mark, reader) == [1]
    finally:
        reader.execute("RESET ROLE")
        db.admin.execute(f"DROP OWNED BY {role}; DROP ROLE {role}")
