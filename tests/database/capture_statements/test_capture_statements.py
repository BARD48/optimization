import sqlite3
from contextlib import closing

import pytest

from velopt.database.capture_statements import baseline, record_statements


@pytest.fixture
def connection():
    with closing(sqlite3.connect(":memory:")) as opened:
        opened.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT, n INTEGER)")
        opened.execute("CREATE INDEX item_name ON item (name)")
        opened.executemany(
            "INSERT INTO item (name, n) VALUES (?, ?)", ((f"n{i}", i) for i in range(50))
        )
        opened.commit()
        yield opened


def content(connection):
    query = "SELECT name, sql FROM sqlite_master"
    rows = connection.execute("SELECT * FROM item ORDER BY id").fetchall()
    return rows, connection.execute(query).fetchall()


def sent(connection, work):
    return [one.sql for one in record_statements(connection, work)]


def test_order_and_values_are_those_of_the_code(connection):
    def work(db):
        wanted = [3]
        assert db.execute("SELECT name FROM item WHERE n = ?", wanted).fetchone() == ("n3",)
        wanted.clear()  # the record is not a view of the caller's list
        db.execute("SELECT 1 WHERE :a = :b", {"a": 1, "b": "x"})
        cursor = db.cursor()
        cursor.execute("SELECT n FROM item WHERE id < 4")
        assert [n for (n,) in cursor] == [0, 1, 2]
        assert cursor.description[0][0] == "n" and cursor.connection is db

    one, two, three = record_statements(connection, work)
    assert (one.sql, one.parameters) == ("SELECT name FROM item WHERE n = ?", (3,))
    assert two.parameters == {"a": 1, "b": "x"}
    assert (three.sql, three.parameters) == ("SELECT n FROM item WHERE id < 4", ())


def test_a_wrong_statement_fails_as_it_would_alone(connection):
    for sql, values in (("SELECT * FROM item WHERE n = ?", (1, 2)), ("SELECT nothing", ())):
        errors = []
        for run in (
            lambda sql=sql, values=values: connection.execute(sql, values),
            lambda sql=sql, values=values: record_statements(
                connection, lambda db: db.execute(sql, values)
            ),
        ):
            with pytest.raises(sqlite3.Error) as caught:
                run()
            errors.append((type(caught.value), str(caught.value)))
        assert errors[0] == errors[1]


def test_nothing_is_written_and_the_code_sees_its_changes(connection):
    before = content(connection)

    def work(db):
        with db:
            db.execute("INSERT INTO item (name, n) VALUES ('new', 99)")
            assert db.in_transaction
        assert not db.in_transaction
        db.execute("DELETE FROM item WHERE n < 10")
        db.commit()
        db.execute("CREATE TABLE more (x)")
        db.execute("INSERT INTO more SELECT count(*) FROM item")
        assert db.execute("SELECT x FROM more").fetchone() == (41,)

    assert len(record_statements(connection, work)) == 5
    assert content(connection) == before and not connection.in_transaction


def test_rollback_takes_back_to_the_last_commit(connection):
    def work(db):
        count = "SELECT count(*) FROM item"
        db.execute("DELETE FROM item WHERE n < 10")
        db.commit()
        db.execute("DELETE FROM item WHERE n < 20")
        db.rollback()
        assert db.execute(count).fetchone() == (40,)
        with pytest.raises(ZeroDivisionError), db:
            db.execute("DELETE FROM item")
            raise ZeroDivisionError
        assert db.execute(count).fetchone() == (40,)
        db.execute("BEGIN IMMEDIATE")
        assert db.in_transaction
        db.execute("DELETE FROM item")
        db.execute("/* never mind */ ROLLBACK")
        assert db.execute(count).fetchone() == (40,)
        db.execute("SAVEPOINT mine")
        db.execute("DELETE FROM item")
        db.execute("ROLLBACK TO mine")
        db.execute("RELEASE mine")
        db.execute("DELETE FROM item WHERE n < 30")
        db.execute("-- done\nCOMMIT;")
        db.close()
        assert db.execute(count).fetchone() == (20,)

    before = content(connection)
    statements = sent(connection, work)
    assert "BEGIN IMMEDIATE" in statements and "-- done\nCOMMIT;" in statements
    assert content(connection) == before


def test_an_error_is_raised_and_everything_rolled_back(connection):
    before = content(connection)

    def work(db):
        db.execute("DELETE FROM item")
        db.commit()
        db.execute("INSERT INTO item (id) VALUES (1), (1)")

    with pytest.raises(sqlite3.IntegrityError):
        record_statements(connection, work)
    assert content(connection) == before and not connection.in_transaction


def test_no_other_way_out_of_the_transaction(connection):
    before = content(connection)

    def work(db):
        db.execute("DELETE FROM item")
        connection.execute("COMMIT")  # past the stand-in

    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        record_statements(connection, work)
    assert content(connection) == before
    connection.execute("BEGIN")
    connection.execute("COMMIT")  # and now it works again


def test_the_callers_transaction_goes_on(connection):
    connection.execute("DELETE FROM item WHERE n < 10")

    def work(db):
        db.execute("DELETE FROM item")
        db.commit()

    record_statements(connection, work)
    assert connection.in_transaction
    assert connection.execute("SELECT count(*) FROM item").fetchone() == (40,)
    connection.rollback()
    assert connection.execute("SELECT count(*) FROM item").fetchone() == (50,)


def test_plans_tell_a_search_from_a_scan(connection):
    def work(db):
        db.execute("SELECT * FROM item WHERE name = ?", ("n1",))
        db.execute("SELECT * FROM item WHERE lower(name) = ?", ("n1",))
        db.execute("SELECT name FROM item")
        db.execute("CREATE TEMP TABLE t AS SELECT 1 AS x")
        db.execute("SELECT x FROM t JOIN item ON item.id = t.x")  # gone after the rollback
        db.execute("SELECT 1")

    plans = [one.plan for one in record_statements(connection, work)]
    assert "item_name" in plans[0][0].detail
    scans = [any(step.is_full_scan for step in plan) for plan in plans]
    assert scans == [False, True, False, False, True, False]
    query = "SELECT (SELECT max(n) FROM item WHERE id < a.id) FROM item a"
    nested = record_statements(connection, lambda db: db.execute(query))
    assert {step.depth for step in nested[0].plan} == {0, 1}


def test_the_plan_is_that_of_the_same_text_with_literals(connection):
    captured = record_statements(
        connection, lambda db: db.execute("SELECT n FROM item WHERE name = ? ORDER BY n", ("n7",))
    )
    pasted = baseline.explain_pasted(
        connection, ["SELECT n FROM item WHERE name = 'n7' ORDER BY n"]
    )
    assert captured[0].plan == pasted[0].plan and len(captured[0].plan) == 2


def test_values_are_never_shown(connection):
    def work(db):
        db.execute("SELECT * FROM item WHERE name = ? AND n = ?", ("secret", 5))
        db.execute("SELECT :who", {"who": "secret"})

    captured = record_statements(connection, work)
    shown = repr(captured) + "".join(str(one) for one in captured)
    assert "secret" not in shown
    assert "[str, int]" in shown and "[who: str]" in shown and "item_name" in shown


def test_many_rows_and_scripts(connection):
    def work(db):
        rows = ((f"m{i}", i) for i in range(1000, 1010))
        db.executemany("INSERT INTO item (name, n) VALUES (?, ?)", rows)
        assert db.execute("SELECT count(*) FROM item WHERE n >= 1000").fetchone() == (10,)
        db.executemany("DELETE FROM item WHERE n = ?", [])
        db.executescript(
            "CREATE TABLE s (x); INSERT INTO s VALUES ('a;b');"
            "CREATE TRIGGER g AFTER INSERT ON s BEGIN DELETE FROM s; SELECT 1; END;"
            " -- the end\n"
        )
        assert db.execute("SELECT x FROM s").fetchone() == ("a;b",)

    before = content(connection)
    captured = record_statements(connection, work)
    assert captured[0].parameters == ("m1000", 1000)
    assert captured[2].parameters == ()
    assert len(captured) == 7
    assert content(connection) == before


def test_attributes_reach_the_real_connection(connection):
    def work(db):
        db.row_factory = sqlite3.Row
        assert db.execute("SELECT n FROM item").fetchone()["n"] == 0
        cursor = db.cursor()
        cursor.arraysize = 7
        assert len(cursor.execute("SELECT n FROM item").fetchmany()) == 7

    record_statements(connection, work)
    assert connection.row_factory is sqlite3.Row


def test_code_that_sends_nothing(connection):
    assert record_statements(connection, lambda db: None) == []
    assert not connection.in_transaction
