import random
import sqlite3
from contextlib import closing

import pytest

from velopt.database.status_on_change import StatusWriter, baseline, is_silent


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_only_changes_are_written(clock):
    written = []
    writer = StatusWriter(written.append, longest_silence=60, clock=clock)
    states = ["idle", "idle", "busy", "busy", "idle", None, None, 0, 0, ""]
    answers = [writer.report(state) for state in states]
    assert written == ["idle", "busy", "idle", None, 0, ""]
    assert answers == [True, False, True, False, True, True, False, True, False, True]


def test_an_unchanged_status_is_repeated_after_the_longest_silence(clock):
    written = []
    writer = StatusWriter(lambda state: written.append(clock.now), longest_silence=10, clock=clock)
    for second in range(35):
        clock.now = float(second)
        writer.report("idle")
    assert written == [0, 10, 20, 30]


def test_a_change_starts_the_silence_anew(clock):
    written = []
    writer = StatusWriter(
        lambda state: written.append((clock.now, state)), longest_silence=10, clock=clock
    )
    for second in range(20):
        clock.now = float(second)
        writer.report("a" if second < 7 else "b")
    assert written == [(0, "a"), (7, "b"), (17, "b")]


def test_a_new_writer_writes_first(clock):
    written = []
    StatusWriter(written.append, clock=clock).report("idle")
    StatusWriter(written.append, clock=clock).report("idle")
    assert written == ["idle", "idle"]


def test_after_a_failed_write_the_next_report_is_written(clock):
    stored, broken = [], []

    def write(state):
        if broken:
            raise broken.pop()
        stored.append(state)

    writer = StatusWriter(write, clock=clock)
    assert writer.report("idle")
    broken.append(sqlite3.OperationalError("database is locked"))
    with pytest.raises(sqlite3.OperationalError):
        writer.report("busy")
    # It may have been stored or not; neither value may be taken for known.
    assert writer.report("idle") and not writer.report("idle")
    assert stored == ["idle", "idle"]


def test_a_status_changed_in_place_is_a_change(clock):
    written = []
    writer = StatusWriter(lambda state: written.append(repr(state)), clock=clock)
    status = {"done": 1, "failed": []}
    assert writer.report(status)
    assert not writer.report(status)
    status["failed"].append("x")
    assert writer.report(status)
    assert written == ["{'done': 1, 'failed': []}", "{'done': 1, 'failed': ['x']}"]


@pytest.mark.parametrize("seed", range(3))
def test_the_reader_sees_the_same_and_knows_who_is_alive(clock, seed):
    pick = random.Random(seed)
    options = {"longest_silence": 20.0, "tick": 2.0, "margin": 1.0}
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE worker (name TEXT PRIMARY KEY, state TEXT, at REAL)")

        def write_as(name):
            def write(state):
                clock.now += pick.random() * 0.4  # a slow write
                with connection:
                    connection.execute(
                        "INSERT OR REPLACE INTO worker VALUES (?, ?, ?)", (name, state, clock.now)
                    )

            return write

        ours = StatusWriter(write_as("ours"), longest_silence=20, clock=clock)
        usual = baseline.EveryTick(write_as("usual"))
        state = "idle"
        for tick in range(400):
            clock.now = max(clock.now, tick * 2.0)
            state = pick.choice(["idle", "busy"]) if pick.random() < 0.05 else state
            ours.report(state)
            usual.report(state)
            rows = connection.execute("SELECT state, at FROM worker ORDER BY name").fetchall()
            assert rows[0][0] == rows[1][0] == state
            just_before_the_next = (tick + 1) * 2.0
            assert not is_silent(just_before_the_next - rows[0][1], **options)
        last = connection.execute("SELECT at FROM worker WHERE name = 'ours'").fetchone()[0]
        assert is_silent(clock.now + 25 - last, **options)


def test_the_limit_of_silence():
    assert not is_silent(66.0, longest_silence=60, tick=1)
    assert is_silent(66.1, longest_silence=60, tick=1)


def test_bad_arguments():
    with pytest.raises(ValueError, match="positive"):
        StatusWriter(print, longest_silence=0)
    for options in (
        {"longest_silence": 0, "tick": 1},
        {"longest_silence": 1, "tick": 0},
        {"longest_silence": 1, "tick": 1, "margin": -1},
    ):
        with pytest.raises(ValueError, match="positive"):
            is_silent(1, **options)
