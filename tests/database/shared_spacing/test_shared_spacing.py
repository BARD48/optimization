import random
import sqlite3
import threading
from contextlib import closing
from itertools import pairwise

import pytest

from velopt.database.shared_spacing import Slot, baseline, claim_slot, create_slots


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "slots.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        create_slots(connection)
        create_slots(connection)  # harmless at every start
    return path


@pytest.fixture
def connection(path):
    with closing(sqlite3.connect(path)) as opened:
        yield opened


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def test_the_first_call_starts_at_once_and_the_next_ones_line_up(connection):
    clock = Clock()
    slots = [claim_slot(connection, "a", 0.5, clock=clock) for _ in range(3)]
    assert slots == [Slot(1000.0, 0.0), Slot(1000.5, 0.5), Slot(1001.0, 1.0)]
    assert claim_slot(connection, "b", 0.5, clock=clock) == Slot(1000.0, 0.0)  # its own line
    clock.now = 1001.25
    assert claim_slot(connection, "a", 0.5, clock=clock) == Slot(1001.5, 0.25)
    clock.now = 2000.0  # nobody called for long: no credit is saved up
    assert [claim_slot(connection, "a", 0.5, clock=clock).at for _ in range(2)] == [2000.0, 2000.5]


def test_alone_it_equals_a_timer_in_the_process(connection):
    pick, clock = random.Random(4), Clock()
    timer = baseline.LocalSpacing(clock=clock)
    for _ in range(200):
        clock.now += pick.choice([0, 0.125, 0.5, 3])
        target, distance = pick.choice("ab"), pick.choice([0.25, 1.0])
        ours = claim_slot(connection, target, distance, longest_wait=2, clock=clock)
        assert ours == timer.claim_slot(target, distance, longest_wait=2)


def test_the_line_is_bounded_and_a_refusal_takes_nothing(connection):
    clock = Clock()
    taken = [claim_slot(connection, "a", 1, longest_wait=3, clock=clock) for _ in range(9)]
    assert [slot and slot.wait for slot in taken] == [0, 1, 2, 3, *[None] * 5]
    clock.now += 1
    assert claim_slot(connection, "a", 1, longest_wait=3, clock=clock) == Slot(1004.0, 3.0)
    assert claim_slot(connection, "a", 1, longest_wait=0, clock=clock) is None
    assert claim_slot(connection, "b", 1, longest_wait=0, clock=clock) == Slot(1001.0, 0.0)


def test_threads_with_connections_of_their_own_keep_the_distance(path):
    slots, errors, start = [], [], threading.Barrier(6)

    def work():
        try:
            with closing(sqlite3.connect(path, timeout=20)) as mine:
                mine.execute("PRAGMA synchronous = OFF")
                start.wait(10)
                for _ in range(20):
                    slots.append(claim_slot(mine, "a", 0.01))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors
    starts = sorted(slot.at for slot in slots)
    assert len(starts) == 120
    assert all(b - a > 0.01 - 2e-6 for a, b in pairwise(starts))


def test_a_caller_that_dies_with_its_slot_blocks_nobody(path):
    clock = Clock()
    dying = sqlite3.connect(path)
    assert claim_slot(dying, "a", 1, clock=clock) == Slot(1000.0, 0.0)
    dying.close()  # it never made its call
    with closing(sqlite3.connect(path, timeout=0)) as other:
        assert claim_slot(other, "a", 1, clock=clock) == Slot(1001.0, 1.0)


def test_a_clock_that_was_set_back_keeps_the_distance(connection):
    clock = Clock()
    assert claim_slot(connection, "a", 1, clock=clock).at == 1000.0
    clock.now -= 5
    assert claim_slot(connection, "a", 1, clock=clock) == Slot(1001.0, 6.0)
    clock.now -= 100
    assert claim_slot(connection, "a", 1, clock=clock) is None


def test_a_wait_for_the_lock_is_not_counted_as_time_before_it(path):
    order = []

    class Watched(sqlite3.Connection):
        def execute(self, sql, *arguments):
            order.append(sql.split()[0])
            return super().execute(sql, *arguments)

    with closing(sqlite3.connect(path, factory=Watched)) as connection:
        claim_slot(connection, "a", 1, clock=lambda: order.append("clock") or 1000.0)
    assert order == ["BEGIN", "clock", "INSERT"]


def test_a_busy_database_takes_nothing(path):
    clock = Clock()
    with (
        closing(sqlite3.connect(path)) as writer,
        closing(sqlite3.connect(path, timeout=0)) as other,
    ):
        writer.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            claim_slot(other, "a", 1, clock=clock)
        assert not other.in_transaction
        writer.rollback()
        assert claim_slot(other, "a", 1, clock=clock) == Slot(1000.0, 0.0)


def test_misuse(connection):
    for distance, longest in ((0, 1), (-1, 1), (1, -1)):
        with pytest.raises(ValueError, match="positive"):
            claim_slot(connection, "a", distance, longest_wait=longest)
    connection.execute("BEGIN")
    with pytest.raises(sqlite3.ProgrammingError, match="transaction"):
        claim_slot(connection, "a", 1)
    connection.rollback()
    with pytest.raises(ZeroDivisionError):
        claim_slot(connection, "a", 1, clock=lambda: 1 / 0)
    assert not connection.in_transaction
