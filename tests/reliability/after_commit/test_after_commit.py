import contextlib
import logging
import random
import sqlite3

import pytest

from velopt.reliability.after_commit import AfterCommit
from velopt.reliability.after_commit.baseline import EffectInside


class Undo(Exception):
    pass


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:", isolation_level=None)
    connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    connection.execute("CREATE TABLE child (t INTEGER REFERENCES t DEFERRABLE INITIALLY DEFERRED)")
    yield connection
    connection.close()


def rows(db):
    return [number for (number,) in db.execute("SELECT id FROM t ORDER BY id")]


@pytest.mark.parametrize("seed", range(30))
def test_effects_are_those_of_the_rows_that_were_kept(db, seed):
    pick, effects, number = random.Random(seed), [], 0
    work = AfterCommit(db.execute)

    def block(depth):
        nonlocal number
        with contextlib.suppress(Undo), work.atomic():
            for _ in range(pick.randint(0, 4)):
                if depth < 4 and pick.random() < 0.5:
                    block(depth + 1)
                else:
                    number += 1
                    db.execute("INSERT INTO t VALUES (?)", (number,))
                    work.on_commit(lambda number=number: effects.append(number))
            if pick.random() < 0.3:
                raise Undo
            if depth:
                assert not set(effects) & set(range(begun, number + 1))

    for _ in range(20):
        begun = number + 1
        block(0)
        assert not db.in_transaction
        assert effects == rows(db)
    assert effects


def test_nothing_runs_before_the_commit_is_done(db):
    work, seen = AfterCommit(db.execute), []
    with work.atomic():
        db.execute("INSERT INTO t VALUES (1)")
        work.on_commit(lambda: seen.append((db.in_transaction, rows(db))))
        with work.atomic():
            work.on_commit(lambda: seen.append("inner"))
        assert seen == []
    assert seen == [(False, [1]), "inner"]


def test_the_usual_way_has_effects_of_work_that_was_undone(db):
    for kind, expected in ((EffectInside, ["mail"]), (AfterCommit, [])):
        work, effects = kind(db.execute), []
        with contextlib.suppress(Undo), work.atomic():
            db.execute("INSERT INTO t VALUES (1)")
            work.on_commit(lambda effects=effects: effects.append("mail"))
            raise Undo
        assert effects == expected and rows(db) == []


def test_a_failing_hook_stops_neither_the_others_nor_the_caller(db):
    failures, ran = [], []

    def broken():
        raise ConnectionError("mail server")

    work = AfterCommit(db.execute, on_error=lambda *failure: failures.append(failure))
    with work.atomic():
        db.execute("INSERT INTO t VALUES (1)")
        work.on_commit(broken)
        work.on_commit(lambda: ran.append(1))
    assert ran == [1] and rows(db) == [1]
    assert [(hook, type(error)) for hook, error in failures] == [(broken, ConnectionError)]


def test_failing_hooks_are_logged_by_default(db, caplog):
    def broken():
        raise ConnectionError("mail server")

    with caplog.at_level(logging.ERROR):
        AfterCommit(db.execute).on_commit(broken)
    assert "broken" in caplog.text and "mail server" in caplog.text


def test_a_commit_that_fails_is_a_rollback(db):
    db.execute("PRAGMA foreign_keys = ON")
    work, effects = AfterCommit(db.execute), []
    with pytest.raises(sqlite3.IntegrityError), work.atomic():
        db.execute("INSERT INTO t VALUES (1)")
        db.execute("INSERT INTO child VALUES (99)")  # noticed at the commit
        work.on_commit(lambda: effects.append(1))
    assert effects == [] and rows(db) == [] and not db.in_transaction
    with work.atomic():
        db.execute("INSERT INTO t VALUES (2)")
        work.on_commit(lambda: effects.append(2))
    assert effects == [2] and rows(db) == [2]


def test_a_begin_that_fails_leaves_the_object_usable(db):
    work = AfterCommit(db.execute)
    db.execute("BEGIN")
    with pytest.raises(sqlite3.OperationalError), work.atomic():
        pytest.fail("the block must not run")
    db.execute("ROLLBACK")
    ran = []
    work.on_commit(lambda: ran.append(1))
    assert ran == [1]


def test_a_transaction_that_the_database_has_ended_itself(db):
    work, effects = AfterCommit(db.execute), []
    with pytest.raises(sqlite3.OperationalError), work.atomic():
        work.on_commit(lambda: effects.append(1))
        with contextlib.suppress(Undo), work.atomic():
            db.execute("ROLLBACK")  # as some errors do by themselves
            raise Undo
    assert effects == []


@pytest.mark.parametrize("error", [KeyboardInterrupt, SystemExit, GeneratorExit])
def test_an_interrupt_undoes_the_work(db, error):
    work, effects = AfterCommit(db.execute), []
    with pytest.raises(error), work.atomic(), work.atomic():
        db.execute("INSERT INTO t VALUES (1)")
        work.on_commit(lambda: effects.append(1))
        raise error
    assert effects == [] and rows(db) == [] and not db.in_transaction


def test_a_hook_may_begin_a_transaction_with_hooks(db):
    work, order = AfterCommit(db.execute), []

    def follow_up():
        with work.atomic():
            db.execute("INSERT INTO t VALUES (2)")
            work.on_commit(lambda: order.append("inner"))
        order.append("first")

    with work.atomic():
        work.on_commit(follow_up)
        work.on_commit(lambda: order.append("second"))
    assert order == ["inner", "first", "second"] and rows(db) == [2]
