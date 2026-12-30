import itertools
import random
import sqlite3
import threading
from collections import Counter

import pytest

from velopt.reliability.schedule_slots import SlotClaimer, slot_at
from velopt.reliability.schedule_slots.baseline import SleepLoop


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def claimer(tmp_path, clock):
    return SlotClaimer(tmp_path / "slots.db", lease=50, clock=clock)


def test_slots_follow_from_the_period_alone():
    assert [slot_at(now, 60) for now in (0, 59.9, 60, 61, -0.5)] == [0, 0, 60, 60, -60]
    assert [slot_at(now, 60, 15) for now in (14.9, 15, 75.1)] == [-45, 15, 75]
    with pytest.raises(ValueError):
        slot_at(1, 0)


def test_many_threads_with_connections_of_their_own_run_each_slot_once(tmp_path, clock):
    path, runs, errors = tmp_path / "slots.db", Counter(), []
    barrier = threading.Barrier(8)
    SlotClaimer(path)

    def process():
        try:
            mine = SlotClaimer(path, clock=clock)
            for _ in range(4):
                barrier.wait(20)
                for job in ("a", "b"):
                    claim = mine.claim(job, 100)
                    if claim:
                        runs[job, claim.slot] += 1
                        assert mine.finish(claim)
                if barrier.wait(20) == 0:
                    clock.now += 100
        except Exception as error:
            errors.append(error)
            barrier.abort()

    threads = [threading.Thread(target=process) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
        assert not thread.is_alive()
    assert errors == []
    slots = [1_000_000 + 100 * number for number in range(4)]
    assert runs == {(job, slot): 1 for job in ("a", "b") for slot in slots}


def test_late_questions_and_long_runs_do_not_move_the_schedule(claimer, clock):
    pick, slots, first = random.Random(1), [], slot_at(1_000_000, 60)
    for number in range(20):
        clock.now = first + number * 60 + pick.uniform(0, 30)
        claim = claimer.claim("a", 60)
        slots.append(claim.slot)
        clock.now += pick.uniform(0, 25)
        claimer.finish(claim)
    assert slots == [first + 60 * number for number in range(20)]


def test_the_usual_loop_drifts(clock):
    loop, starts = SleepLoop(clock), []
    for _ in range(2000):
        clock.now += 1
        claim = loop.claim("a", 60)
        if claim:
            starts.append(clock.now)
            clock.now += 5
            loop.finish(claim)
    assert {b - a for a, b in itertools.pairwise(starts)} == {65}


def test_missed_slots_become_one_run(claimer, clock):
    claimer.finish(claimer.claim("a", 60, offset=20))
    clock.now += 60 * 10
    claim = claimer.claim("a", 60, offset=20)
    assert claim.missed == 9 and claim.slot == slot_at(clock.now, 60, 20)
    claimer.finish(claim)
    assert claimer.claim("a", 60, offset=20) is None


def test_slots_that_begin_during_a_run_are_skipped(claimer, clock):
    first = claimer.claim("a", 10)
    clock.now += 35  # three slots begin meanwhile
    assert claimer.claim("a", 10) is None
    assert claimer.finish(first)
    assert claimer.claim("a", 10) is None  # the third one has begun, and is settled
    clock.now += 10
    claim = claimer.claim("a", 10)
    assert claim.missed == 3 and claim.slot == first.slot + 40


def test_a_dead_run_is_replaced_after_its_lease(claimer, clock):
    dead = claimer.claim("a", 10)
    clock.now += 49
    assert claimer.claim("a", 10) is None
    clock.now += 1
    second = claimer.claim("a", 10)
    assert second.slot == dead.slot + 50 and second.token != dead.token
    assert not claimer.renew(dead) and not claimer.finish(dead)
    assert claimer.claim("a", 10) is None  # the late ``finish`` did not end the new run
    assert claimer.finish(second) and not claimer.finish(second)


def test_a_long_run_keeps_its_lease_by_renewing(claimer, clock):
    claim = claimer.claim("a", 10)
    for _ in range(5):
        clock.now += 40
        assert claimer.renew(claim)
        assert claimer.claim("a", 10) is None
    assert claimer.finish(claim)


def test_a_clock_set_back_runs_nothing_twice(claimer, clock):
    start = clock.now
    claimer.finish(claimer.claim("a", 60))
    clock.now -= 3600
    while clock.now < start:
        assert claimer.claim("a", 60) is None
        clock.now += 60
    clock.now = slot_at(start, 60) + 60
    assert claimer.claim("a", 60).slot == slot_at(start, 60) + 60


def test_a_clock_that_was_years_ahead_does_not_stop_the_schedule_for_years(claimer, clock):
    right = clock.now
    clock.now += 10 * 365 * 86_400
    claimer.claim("a", 60)  # and this process died
    clock.now += 86_400
    claimer.finish(claimer.claim("b", 60))
    clock.now = right
    for job in ("a", "b"):
        claim = claimer.claim(job, 60)
        assert (claim.slot, claim.missed) == (slot_at(right, 60), 0)
        claimer.finish(claim)
        assert claimer.claim(job, 60) is None


def test_a_clock_set_forward_runs_the_latest_slot_once(claimer, clock):
    claimer.finish(claimer.claim("a", 60))
    clock.now += 7200
    claimer.finish(claimer.claim("a", 60))
    assert claimer.claim("a", 60) is None


def test_a_changed_period_goes_on_from_the_last_slot(claimer, clock):
    claimer.finish(claimer.claim("a", 3600))
    assert claimer.claim("a", 7200) is None  # its slot began before the last run
    assert claimer.claim("a", 60).missed >= 0


def test_jobs_are_independent_and_known_after_a_restart(tmp_path, clock):
    first = SlotClaimer(tmp_path / "slots.db", clock=clock)
    assert first.claim("a", 60) and first.claim("b", 60)
    again = SlotClaimer(tmp_path / "slots.db", clock=clock)
    assert again.claim("a", 60) is None and again.claim("c", 60)


def test_errors_reach_the_caller_and_nothing_stays_locked(tmp_path, clock):
    with pytest.raises(sqlite3.OperationalError):
        SlotClaimer(tmp_path / "missing" / "slots.db")
    claimer = SlotClaimer(tmp_path / "slots.db", clock=clock)
    with pytest.raises(ValueError):
        claimer.claim("a", 0)
    with pytest.raises(sqlite3.Error):
        claimer.claim(object(), 60)
    assert claimer.claim("a", 60)
    for options in ({"lease": 0}, {"max_ahead": 0}):
        with pytest.raises(ValueError):
            SlotClaimer(tmp_path / "slots.db", **options)
