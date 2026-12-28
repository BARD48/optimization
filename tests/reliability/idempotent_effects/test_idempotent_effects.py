import contextlib
import sqlite3
import subprocess
import sys
import threading

import pytest

from velopt.reliability.idempotent_effects import EffectLog, EffectUnknown, KeyReused
from velopt.reliability.idempotent_effects.benchmark import SUITE


@pytest.fixture(params=["", None], ids=["implicit transactions", "autocommit"])
def db(request):
    with contextlib.closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE t (value)")
        opened.commit()
        yield opened


def insert(value, result=None):
    def effect(connection):
        connection.execute("INSERT INTO t VALUES (?)", (value,))
        return result

    return effect


def values(db):
    return [value for (value,) in db.execute("SELECT value FROM t ORDER BY rowid")]


@pytest.mark.parametrize("result", [None, 0, "text", {"a": [1, 2]}, (1, 2)])
def test_a_repetition_gets_the_first_result_and_changes_nothing(db, result):
    log = EffectLog(db)
    first = log.once("k", {"a": 1, "b": 2}, insert("x", result))
    again = log.once("k", {"b": 2, "a": 1}, insert("never", "other"))
    assert first == again == (list(result) if isinstance(result, tuple) else result)
    assert values(db) == ["x"]
    log.once("other key", {"a": 1, "b": 2}, insert("y"))
    assert values(db) == ["x", "y"]
    assert not db.in_transaction


def test_the_same_key_with_other_content_is_refused(db):
    log = EffectLog(db)
    log.once("k", [1], insert("x"))
    with pytest.raises(KeyReused):
        log.once("k", [2], insert("y"))
    with pytest.raises(KeyReused):
        log.once_outside("k", [2], lambda: pytest.fail("must not run"))
    assert values(db) == ["x"]


def test_a_failed_effect_leaves_nothing_and_can_be_delivered_again(db):
    log = EffectLog(db)

    def fails(connection):
        insert("half")(connection)
        raise ConnectionError

    with pytest.raises(ConnectionError):
        log.once("k", 1, fails)
    with pytest.raises(TypeError):
        log.once("k", 1, insert("half", object()))  # the result cannot be stored
    assert values(db) == [] and not db.in_transaction
    log.once("k", 1, insert("whole"))
    assert values(db) == ["whole"]


@pytest.mark.parametrize("how", ["commit", "rollback", "script"])
def test_an_effect_that_ends_the_transaction_is_found_out(db, how):
    log = EffectLog(db)

    def careless(connection):
        insert("x")(connection)
        if how == "script":
            connection.executescript("SELECT 1;")  # commits first
        else:
            getattr(connection, how)()

    with pytest.raises(RuntimeError, match="must not commit"):
        log.once("k", 1, careless)
    if how == "rollback":
        assert log.once("k", 1, insert("y", "fine")) == "fine"
    else:  # the effect is there without a result, and the log says so
        with pytest.raises(EffectUnknown):
            log.once("k", 1, insert("y"))
        assert values(db) == ["x"]


def test_an_open_transaction_of_the_caller_is_refused_and_untouched(db):
    log = EffectLog(db)
    db.execute("BEGIN")
    db.execute("INSERT INTO t VALUES ('mine')")
    with pytest.raises(RuntimeError, match="already inside"):
        log.once("k", 1, insert("x"))
    db.execute("COMMIT")
    assert values(db) == ["mine"]


def test_an_outside_effect_without_an_answer_is_unknown_until_settled(db):
    log, calls = EffectLog(db), []

    def times_out():
        calls.append(1)
        raise TimeoutError

    with pytest.raises(TimeoutError):
        log.once_outside("k", "hello", times_out)
    for _ in range(2):
        with pytest.raises(EffectUnknown):
            log.once_outside("k", "hello", times_out)
    assert log.settle("k", "arrived") == "arrived"
    assert log.once_outside("k", "hello", times_out) == "arrived"
    assert calls == [1]
    for late in (lambda: log.settle("k", 1), lambda: log.forget("k"), lambda: log.forget("?")):
        with pytest.raises(KeyError):
            late()


def test_an_outside_effect_that_did_not_happen_can_be_repeated(db):
    log, answers = EffectLog(db), [ConnectionRefusedError(), TimeoutError(), "sent"]

    def send():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def deliver():
        return log.once_outside("k", 1, send, not_done=(ConnectionRefusedError,))

    with pytest.raises(ConnectionRefusedError):
        deliver()
    with pytest.raises(TimeoutError):  # tried again, because a refusal proves nothing was sent
        deliver()
    with pytest.raises(EffectUnknown):
        deliver()
    log.forget("k")
    assert deliver() == deliver() == "sent"


def test_purge_forgets_old_results_and_keeps_the_unknown(db):
    now = [0.0]
    log = EffectLog(db, clock=lambda: now[0])
    log.once("old", 1, insert("a"))
    with pytest.raises(TimeoutError):
        log.once_outside("unknown", 1, lambda: (_ for _ in ()).throw(TimeoutError))
    now[0] = 100
    log.once("new", 1, insert("b"))
    assert log.purge(50) == 1
    log.once("old", 1, insert("a again"))
    log.once("new", 1, insert("never"))
    with pytest.raises(EffectUnknown):
        log.once_outside("unknown", 1, lambda: None)
    assert values(db) == ["a", "b", "a again"]


CRASH = """
import os, sqlite3, sys
from velopt.reliability.idempotent_effects import EffectLog
db = sqlite3.connect(sys.argv[1])
log = EffectLog(db)
def inside(connection):
    connection.execute("INSERT INTO t VALUES ('half')")
    if sys.argv[2] == "inside":
        os._exit(7)
if sys.argv[2] == "inside":
    log.once("k", 1, inside)
else:
    log.once_outside("k", 1, lambda: os._exit(7))
"""


@pytest.mark.parametrize("where", ["inside", "outside"])
def test_a_crash_in_the_middle(tmp_path, where):
    path = tmp_path / "data.db"
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE t (value)")
        db.commit()
        done = subprocess.run(
            [sys.executable, "-c", CRASH, str(path), where], timeout=20, check=False
        )
        assert done.returncode == 7
        log = EffectLog(db)
        if where == "inside":  # neither the effect nor its key, so the next delivery runs
            assert values(db) == []
            log.once("k", 1, insert("whole"))
            assert values(db) == ["whole"]
        else:
            with pytest.raises(EffectUnknown):
                log.once_outside("k", 1, lambda: pytest.fail("must not run again"))


def test_the_same_key_from_many_threads_has_one_effect(tmp_path):
    path = tmp_path / "data.db"
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE t (value)")
        db.commit()
    barrier, answers = threading.Barrier(5, timeout=5), []

    def deliver(name):
        with contextlib.closing(sqlite3.connect(path, timeout=20)) as db:
            log = EffectLog(db)
            for key in range(3):
                barrier.wait()
                answers.append((key, log.once(str(key), key, insert(key, name))))

    threads = [threading.Thread(target=deliver, args=(n,), daemon=True) for n in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    with contextlib.closing(sqlite3.connect(path)) as db:
        assert values(db) == [0, 1, 2]
    assert len(answers) == 15
    assert len(set(answers)) == 3  # everybody got the answer of the one that ran


def test_the_benchmark_shows_double_bookings():
    deliveries = SUITE.datasets["small"]()
    usual, log = (variant.run(deliveries) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, log)
    assert usual.booked > usual.ordered == log.booked
