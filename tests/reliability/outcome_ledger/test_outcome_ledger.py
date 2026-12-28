import asyncio
import sqlite3
import subprocess
import sys
import threading

import pytest

from velopt.reliability.outcome_ledger import LedgerTotal, OutcomeLedger, StillRunning


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def make(tmp_path):
    made = []

    def ledger(instance="one", **options):
        made.append(OutcomeLedger(tmp_path / "ledger.sqlite", instance=instance, **options))
        return made[-1]

    yield ledger
    for each in made:
        each.close()


@pytest.fixture
def ledger(make):
    return make()


@pytest.fixture
def rows(tmp_path):
    def read(columns):
        db = sqlite3.connect(tmp_path / "ledger.sqlite")
        try:
            return db.execute(f"SELECT {columns} FROM ledger ORDER BY id").fetchall()
        finally:
            db.close()

    return read


def outcomes(ledger):
    return {outcome: total.entries for outcome, total in ledger.totals().items()}


def test_an_entry_is_there_from_the_start(ledger):
    entry = ledger.open("answer")
    entry.add_cost(3)
    assert ledger.totals() == {"open": LedgerTotal(1, 3)}
    assert ledger.running() == StillRunning(1, 0)
    with entry:
        entry.add_cost(4)
    assert ledger.totals() == {"done": LedgerTotal(1, 7)}
    assert ledger.running() == StillRunning(0, 0)


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (ValueError("bad"), "failed"),
        (OSError(), "failed"),
        (TimeoutError(), "cut"),
        (KeyboardInterrupt(), "cut"),
        (SystemExit(1), "cut"),
        (asyncio.CancelledError(), "abandoned"),
        (GeneratorExit(), "abandoned"),
    ],
)
def test_every_end_has_an_outcome_and_passes_through(ledger, rows, error, outcome):
    with pytest.raises(type(error)) as caught, ledger.open("answer") as entry:
        entry.add_cost(5)
        raise error
    assert caught.value is error
    assert ledger.totals() == {outcome: LedgerTotal(1, 5)}
    ((text,),) = rows("error")
    assert text.startswith(type(error).__name__)


def test_only_the_first_close_counts(ledger):
    with ledger.open("answer") as entry:
        assert entry.close("cut", "over the limit") is True
        assert entry.close("done") is False
    assert outcomes(ledger) == {"cut": 1}


def test_exactly_one_of_many_closes_at_the_same_time(ledger):
    for _ in range(20):
        entry, start, won = ledger.open("answer"), threading.Barrier(6), []

        def close(outcome, entry=entry, start=start, won=won):
            start.wait(10)
            if entry.close(outcome):
                won.append(outcome)

        kinds = ["done", "failed", "abandoned", "cut", "done", "failed"]
        threads = [threading.Thread(target=close, args=(kind,)) for kind in kinds]
        before = outcomes(ledger)
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
            assert not thread.is_alive()
        after = outcomes(ledger)
        assert len(won) == 1
        assert after.get(won[0], 0) == before.get(won[0], 0) + 1
    assert sum(outcomes(ledger).values()) == 20


def test_the_gauge_of_work_without_a_caller(ledger):
    first, second = ledger.open("a"), ledger.open("b")
    first.caller_left()
    first.caller_left()
    assert ledger.running() == StillRunning(2, 1)
    with first:
        pass
    with second:
        pass
    assert ledger.running() == StillRunning(0, 0)
    assert outcomes(ledger) == {"abandoned": 1, "done": 1}


def test_a_crash_leaves_an_open_entry_that_the_next_start_finds(make, rows):
    ledger = make("one", clock=Clock(100.0))
    ledger.open("lost").add_cost(9)
    with ledger.open("finished"):
        pass
    other = make("two")
    running = other.open("somewhere else")
    ledger.close()
    again = make("one", clock=Clock(500.0))
    assert again.found_open == ("lost",)
    assert again.totals()["cut"] == LedgerTotal(1, 9)
    assert rows("closed_at, seconds, error")[0] == (500.0, None, "found open at the start")
    assert running.close("done") is True
    assert make("one").found_open == ()


def test_a_process_that_dies(tmp_path, make):
    program = """
import os, sys
from velopt.reliability.outcome_ledger import OutcomeLedger
entry = OutcomeLedger(sys.argv[1], instance="one").open("lost")
entry.add_cost(2)
os._exit(3)
"""
    command = [sys.executable, "-c", program, str(tmp_path / "ledger.sqlite")]
    assert subprocess.run(command, timeout=60, check=False).returncode == 3
    ledger = make("one")
    assert ledger.found_open == ("lost",) and ledger.totals() == {"cut": LedgerTotal(1, 2)}


def test_a_stream_of_which_only_a_part_is_read(ledger):
    def stream(name):
        with ledger.open(name) as entry:
            for number in range(5):
                entry.add_cost(1)
                yield number

    assert list(stream("whole")) == [0, 1, 2, 3, 4]
    part = stream("part")
    assert [next(part), next(part)] == [0, 1]
    assert ledger.running() == StillRunning(1, 0)
    part.close()
    assert ledger.totals() == {"done": LedgerTotal(1, 5), "abandoned": LedgerTotal(1, 2)}


def test_async_streams_cancellation_and_time_limits(ledger):
    async def stream(name):
        with ledger.open(name) as entry:
            for number in range(3):
                entry.add_cost(1)
                yield number
                await asyncio.sleep(0)

    async def forever(name, limit=None):
        with ledger.open(name):
            async with asyncio.timeout(limit):
                await asyncio.Event().wait()

    async def main():
        assert [number async for number in stream("whole")] == [0, 1, 2]
        part = stream("part")
        await anext(part)
        await part.aclose()
        with pytest.raises(TimeoutError):
            await forever("limited", 0)
        task = asyncio.create_task(forever("cancelled"))
        await asyncio.sleep(0)
        assert ledger.running() == StillRunning(1, 0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main())
    assert outcomes(ledger) == {"done": 1, "abandoned": 2, "cut": 1}


def test_cost_that_arrives_late_is_booked(ledger):
    with ledger.open("answer") as entry:
        entry.add_cost(0.5)
    entry.add_cost(0.25)
    assert ledger.totals() == {"done": LedgerTotal(1, 0.75)}


def test_stamps_and_durations(make, rows):
    clock, timer = Clock(1000.0), Clock(5.0)
    ledger = make(clock=clock, timer=timer)
    with ledger.open("answer"):
        clock.now, timer.now = 900.0, 7.5  # the time of day may be set back
    assert rows("opened_at, closed_at, seconds") == [(1000.0, 900.0, 2.5)]


def test_totals_and_forgetting_by_time(make):
    clock = Clock(10.0)
    ledger = make(clock=clock)
    for moment in (10.0, 20.0, 30.0):
        clock.now = moment
        ledger.open("answer").close("done")
    clock.now = 15.0
    ledger.open("still running")
    assert {name: total.entries for name, total in ledger.totals(20.0).items()} == {"done": 2}
    assert ledger.forget(25.0) == 2
    assert outcomes(ledger) == {"done": 1, "open": 1}


def test_a_broken_ledger_does_not_hide_what_happened(make):
    ledger = make()
    with pytest.raises(asyncio.CancelledError), ledger.open("answer"):
        ledger.close()
        raise asyncio.CancelledError
    assert make().found_open == ("answer",)
    ledger = make("other")
    with pytest.raises(sqlite3.Error), ledger.open("answer"):
        ledger.close()


def test_wrong_outcome(ledger):
    with pytest.raises(ValueError, match="done, failed, abandoned, cut"):
        ledger.open("answer").close("finished")
