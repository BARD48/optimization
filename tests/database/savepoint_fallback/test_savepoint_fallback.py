import asyncio
import sqlite3
from contextlib import closing

import pytest

from velopt.database.savepoint_fallback import with_fallback
from velopt.database.savepoint_fallback.baseline import with_retry


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE items (name PRIMARY KEY)")
        yield opened


def content(connection):
    return [name for (name,) in connection.execute("SELECT name FROM items ORDER BY rowid")]


def add(*names):
    def step(connection):
        for name in names:
            connection.execute("INSERT INTO items VALUES (?)", (name,))
        return names

    return step


def raising(error, *names):
    def step(connection):
        add(*names)(connection)
        raise error

    return step


def never(connection):
    raise AssertionError("the slow way must not run")


def test_the_fast_way_is_enough(connection):
    connection.execute("BEGIN")
    add("before")(connection)
    assert with_fallback(connection, add("a", "b"), never, on=ValueError) == ("a", "b")
    assert connection.in_transaction and content(connection) == ["before", "a", "b"]


def test_a_failed_attempt_is_undone_and_earlier_work_stays(connection):
    connection.execute("BEGIN")
    add("before")(connection)
    result = with_fallback(connection, add("a", "a"), add("a", "c"), on=sqlite3.IntegrityError)
    assert result == ("a", "c") and connection.in_transaction
    connection.commit()
    assert content(connection) == ["before", "a", "c"]


@pytest.mark.parametrize("fails", [False, True])
def test_the_same_as_repeating_the_transaction(connection, fails):
    fast = add("a", "before") if fails else add("a", "b")
    slow, on = add("slow"), sqlite3.IntegrityError
    result = with_retry(connection, add("before"), fast, slow, on=on)
    expected = content(connection)
    connection.execute("DELETE FROM items")
    connection.commit()
    connection.execute("BEGIN")
    add("before")(connection)
    assert with_fallback(connection, fast, slow, on=on) == result
    connection.commit()
    assert content(connection) == expected == ["before", *result]


@pytest.mark.parametrize(
    "error", [TypeError("x"), KeyboardInterrupt(), asyncio.CancelledError(), SystemExit(1)]
)
@pytest.mark.parametrize("on", [ValueError, (ValueError, sqlite3.Error)])
def test_other_errors_and_cancellation_pass_through(connection, error, on):
    connection.execute("BEGIN")
    add("before")(connection)
    with pytest.raises(type(error)) as caught:
        with_fallback(connection, raising(error, "half"), never, on=on)
    assert caught.value is error
    assert connection.in_transaction and content(connection) == ["before"]


def test_an_error_of_the_slow_way_leaves_the_transaction_as_it_was(connection):
    connection.execute("BEGIN")
    add("before")(connection)
    fast, slow = raising(ValueError("fast"), "a"), raising(ValueError("slow"), "b")
    with pytest.raises(ValueError, match="slow"):
        with_fallback(connection, fast, slow, on=ValueError)
    assert connection.in_transaction and content(connection) == ["before"]


def test_without_a_transaction_it_is_one_of_its_own(connection):
    with_fallback(connection, raising(ValueError(), "a"), add("b"), on=ValueError)
    assert not connection.in_transaction
    with pytest.raises(TypeError):
        with_fallback(connection, raising(TypeError(), "c"), never, on=ValueError)
    assert not connection.in_transaction and content(connection) == ["b"]


def test_nested_calls(connection):
    def inner(c):
        return with_fallback(c, raising(ValueError(), "x"), add("inner"), on=ValueError)

    def failing_outer(c):
        inner(c)
        raise LookupError

    assert with_fallback(connection, inner, never, on=LookupError) == ("inner",)
    connection.execute("DELETE FROM items")
    connection.commit()
    with_fallback(connection, failing_outer, add("outer"), on=LookupError)
    assert content(connection) == ["outer"] and not connection.in_transaction


def test_a_transaction_the_database_ended_is_not_continued(connection):
    connection.execute("BEGIN")
    add("before")(connection)

    def fast(c):
        c.execute("INSERT OR ROLLBACK INTO items VALUES ('before')")

    with pytest.raises(sqlite3.IntegrityError):
        with_fallback(connection, fast, never, on=sqlite3.IntegrityError)
    assert not connection.in_transaction and content(connection) == []


@pytest.mark.parametrize("on", [(), BaseException, (ValueError, KeyboardInterrupt), "ValueError"])
def test_what_cannot_be_listed(connection, on):
    with pytest.raises(ValueError, match="subclasses of Exception"):
        with_fallback(connection, never, never, on=on)
    assert not connection.in_transaction
