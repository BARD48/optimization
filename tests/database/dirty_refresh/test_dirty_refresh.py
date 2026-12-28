import sqlite3
import threading
from contextlib import closing

import pytest

from velopt.database.dirty_refresh import RefreshGate
from velopt.database.dirty_refresh.baseline import refresh_every_time


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(params=["", None], ids=["implicit", "autocommit"])
def connection(request):
    with closing(sqlite3.connect(":memory:", isolation_level=request.param)) as opened:
        opened.execute("CREATE TABLE source (n INTEGER)")
        opened.execute("CREATE TABLE derived (n INTEGER)")
        yield opened


@pytest.fixture
def gate(connection, clock):
    gate = RefreshGate(connection, "totals", 10, clock=clock)
    gate.create()
    return gate


def ran(gate, action=lambda: None):
    return gate.refresh(action)


def test_runs_once_for_each_change(connection, gate, clock):
    assert ran(gate) and not ran(gate)
    clock.now += 100
    assert not ran(gate)
    gate.mark()
    gate.mark()
    connection.commit()
    assert ran(gate)
    clock.now += 100
    assert not ran(gate)


def test_the_baseline_runs_every_time():
    calls = []
    assert [refresh_every_time(lambda: calls.append(1)) for _ in range(3)] == [True] * 3
    assert len(calls) == 3


@pytest.mark.parametrize(("later", "runs"), [(0, False), (9.9, False), (10, True), (-50, True)])
def test_the_interval_also_with_a_clock_set_back(connection, gate, clock, later, runs):
    ran(gate)
    gate.mark()
    connection.commit()
    clock.now += later
    assert ran(gate) is runs
    clock.now += 1000
    assert ran(gate) is not runs


def test_a_mark_set_during_the_refresh_is_not_lost(connection, gate, clock):
    def changed_meanwhile():
        gate.mark()
        connection.commit()

    assert ran(gate, changed_meanwhile)
    assert not ran(gate)
    clock.now += 10
    assert ran(gate)
    clock.now += 10
    assert not ran(gate)


def test_a_mark_that_was_rolled_back_does_not_count(connection, gate, clock):
    ran(gate)
    clock.now += 10
    connection.execute("BEGIN")
    connection.execute("INSERT INTO source VALUES (1)")
    gate.mark()
    connection.rollback()
    assert not ran(gate)


@pytest.mark.parametrize("error", [ValueError("no"), KeyboardInterrupt()])
def test_a_failure_is_raised_and_tried_again_after_the_interval(connection, gate, clock, error):
    def fails():
        connection.execute("BEGIN")
        connection.execute("INSERT INTO derived VALUES (1)")
        raise error

    with pytest.raises(type(error)):
        ran(gate, fails)
    assert not connection.in_transaction
    assert connection.execute("SELECT count(*) FROM derived").fetchone() == (0,)
    assert not ran(gate)
    clock.now += 10
    assert ran(gate)


def test_open_writes_of_the_action_are_committed_with_the_note(connection, gate):
    def writes():
        connection.execute("BEGIN")
        connection.execute("INSERT INTO derived VALUES (1)")

    assert ran(gate, writes) and not connection.in_transaction
    assert connection.execute("SELECT count(*) FROM derived").fetchone() == (1,)


def test_an_overtaken_refresh_asks_for_another_one(connection, gate, clock):
    other = RefreshGate(connection, "totals", 10, clock=clock)
    seen = []

    def slow():
        clock.now += 10
        seen.append(ran(other))

    assert ran(gate, slow) and seen == [True]
    clock.now += 10
    assert ran(gate)
    clock.now += 10
    assert not ran(gate)


def test_gates_are_apart_and_creating_twice_changes_nothing(connection, gate, clock):
    other = RefreshGate(connection, "other", 10, clock=clock)
    other.create()
    assert ran(gate) and ran(other)
    gate.create()
    clock.now += 10
    other.mark()
    connection.commit()
    assert not ran(gate) and ran(other)


def test_one_refresher_among_many_and_marks_are_seen_after_the_commit(tmp_path, clock):
    path = tmp_path / "gate.db"
    start = threading.Barrier(8, timeout=10)
    counted, errors = [], []

    def worker():
        try:
            with closing(sqlite3.connect(path, timeout=10)) as connection:
                gate = RefreshGate(connection, "totals", 10, clock=clock)
                start.wait()
                if gate.refresh(lambda: None):
                    counted.append(1)
        except Exception as error:
            errors.append(error)

    def round_of_all():
        counted.clear()
        threads = [threading.Thread(target=worker, daemon=True) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        assert not errors and not any(thread.is_alive() for thread in threads)
        return len(counted)

    with closing(sqlite3.connect(path)) as writer:
        gate = RefreshGate(writer, "totals", 10, clock=clock)
        gate.create()
        assert round_of_all() == 1
        clock.now += 10
        gate.mark()
        with closing(sqlite3.connect(path, timeout=0)) as reader:
            # The mark is not committed, and asking works beside the open write.
            assert not RefreshGate(reader, "totals", 10, clock=clock).refresh(lambda: None)
        writer.commit()
        assert round_of_all() == 1
        clock.now += 10
        assert round_of_all() == 0


def test_refused(connection, gate):
    connection.execute("BEGIN")
    with pytest.raises(RuntimeError, match="commit before"):
        ran(gate)
    connection.rollback()
    with pytest.raises(LookupError, match="create"):
        RefreshGate(connection, "unknown", 1).mark()
    connection.rollback()
    for interval in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="interval"):
            RefreshGate(connection, "x", interval)
    with pytest.raises(ValueError, match="not a plain"):
        RefreshGate(connection, "x", 1, table="a b")
