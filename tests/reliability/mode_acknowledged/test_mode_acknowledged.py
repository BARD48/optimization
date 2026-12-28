import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from velopt.reliability.mode_acknowledged import (
    ModeReplaced,
    ModeSwitch,
    NotAcknowledged,
    OutOfTouch,
)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def switch(tmp_path, clock):
    switch = ModeSwitch(tmp_path / "mode.sqlite", default="write", lifetime=10, clock=clock)
    yield switch
    switch.close()


@pytest.fixture
def wait(switch, clock):
    """Wait with a clock that goes on by ``poll``; ``then`` runs at each step."""

    def waiting(revision, timeout=0.0, then=lambda: None):
        def sleep(seconds):
            clock.now += seconds
            then()

        return switch.wait(revision, timeout=timeout, poll=1, sleep=sleep)

    return waiting


def follow(member):
    while (wanted := member.beat()) != member.serving:
        member.serve(wanted)


def test_the_change_waits_for_every_process(switch, wait):
    members = [switch.join(name) for name in ("a", "b", "c")]
    assert [member.serving for member in members] == ["write"] * 3
    revision = switch.ask("read")
    with pytest.raises(NotAcknowledged) as caught:
        wait(revision)
    assert caught.value.missing == tuple(sorted(member.who for member in members))
    follow(members[0])
    assert members[1].beat() == "read" and members[1].serving == "write"
    with pytest.raises(NotAcknowledged, match="b/") as caught:
        wait(revision)
    assert caught.value.missing == (members[1].who, members[2].who)
    follow(members[1])
    follow(members[2])
    agreement = wait(revision)
    assert agreement.confirmed == tuple(member.who for member in members)
    assert agreement.silent == ()


def test_waiting_ends_as_soon_as_the_last_one_has_followed(switch, wait, clock):
    member = switch.join("a")
    revision = switch.ask("read")
    start = clock.now

    def then():
        if clock.now < start + 5:
            member.beat()
        else:
            follow(member)

    wait(revision, timeout=60, then=then)
    assert clock.now == start + 5


def test_the_timeout_is_kept(switch, wait, clock):
    member = switch.join("a")
    start = clock.now
    with pytest.raises(TimeoutError):
        wait(switch.ask("read"), timeout=7.5, then=member.beat)
    assert clock.now == start + 7.5 and switch.wanted() == "read"


def test_a_dead_process_ages_out(switch, wait, clock):
    living, dead = switch.join("living"), switch.join("dead")
    revision = switch.ask("read")
    follow(living)
    start = clock.now
    agreement = wait(revision, timeout=60, then=living.beat)
    assert clock.now == start + 10
    assert agreement.confirmed == (living.who,) and agreement.silent == (dead.who,)


def test_a_process_that_was_away_may_not_go_on_in_the_old_mode(switch, wait, clock):
    member = switch.join("sleeper")
    revision = switch.ask("read")
    clock.now += 4.9
    assert member.serving == "write"
    clock.now += 0.1
    with pytest.raises(OutOfTouch, match="sleeper"):
        _ = member.serving
    clock.now += 5
    assert wait(revision).silent == (member.who,)
    assert member.beat() == "read"
    with pytest.raises(OutOfTouch):  # a report alone does not allow the old mode
        _ = member.serving
    member.serve("read")
    assert member.serving == "read" and wait(revision).confirmed == (member.who,)


def test_a_process_that_was_away_goes_on_if_nothing_has_changed(switch, clock):
    member = switch.join("sleeper")
    clock.now += 100
    member.beat()
    assert member.serving == "write"


def test_a_late_joiner_starts_with_the_wanted_mode(switch, wait):
    revision = switch.ask("read")
    late = switch.join("late")
    assert late.serving == "read"
    assert wait(revision).confirmed == (late.who,)


def test_there_and_back_needs_a_new_answer(switch, wait):
    """A process that has heard of B, and is just changing to it, has not confirmed the new A."""
    member = switch.join("a")
    first = switch.ask("read")
    heard = member.beat()
    back = switch.ask("write")
    with pytest.raises(ModeReplaced, match="write"):
        wait(first)
    with pytest.raises(NotAcknowledged):
        wait(back)
    assert member.serve(heard) == "write"
    with pytest.raises(NotAcknowledged):
        wait(back)
    follow(member)
    wait(back)


def test_asking_for_the_same_again_is_not_a_change(switch, wait):
    member = switch.join("a")
    first = switch.ask("read")
    follow(member)
    assert switch.ask("read") == first
    wait(first)


def test_nobody_waits_for_a_process_that_left(switch, wait):
    member = switch.join("a")
    member.leave()
    with pytest.raises(OutOfTouch):
        _ = member.serving
    assert wait(switch.ask("read")).confirmed == ()
    member.beat()
    assert member.serving == "read"


def test_equal_labels_are_different_processes(switch, wait):
    first, _ = switch.join("worker"), switch.join("worker")
    revision = switch.ask("read")
    follow(first)
    with pytest.raises(NotAcknowledged) as caught:
        wait(revision)
    assert len(caught.value.missing) == 1


def test_switches_with_other_names_are_apart(tmp_path, switch, clock, wait):
    other = ModeSwitch(tmp_path / "mode.sqlite", name="other", default="x", clock=clock)
    member = other.join("a")
    assert member.serving == "x"
    assert wait(switch.ask("read")).confirmed == ()
    assert other.wanted() == "x"
    other.close()


def test_long_gone_processes_are_forgotten(switch, clock, tmp_path):
    for _ in range(5):
        switch.join("a")
    clock.now += 1001
    switch.ask("read")
    db = sqlite3.connect(tmp_path / "mode.sqlite")
    assert db.execute("SELECT count(*) FROM mode_member").fetchone() == (0,)
    db.close()


def test_a_file_that_cannot_be_used(tmp_path, switch, clock):
    member = switch.join("a")
    switch.close()
    clock.now += 5
    with pytest.raises(sqlite3.Error):
        member.beat()
    with pytest.raises(OutOfTouch):
        _ = member.serving
    with pytest.raises(ValueError, match="lifetime"):
        ModeSwitch(tmp_path / "x", default="a", lifetime=0)


def test_no_thread_serves_the_old_mode_after_the_wait(tmp_path):
    path = tmp_path / "live.sqlite"
    done, stop, late = threading.Event(), threading.Event(), []

    def process(number):
        switch = ModeSwitch(path, default="write")
        member = switch.join(str(number))
        ready.release()
        while not stop.is_set():
            # The mode of each piece of work is read before the flag is looked at.
            finished = done.is_set()
            if member.serving == "write" and finished:
                late.append(number)
            wanted = member.beat()
            if wanted != member.serving:
                time.sleep(0.005 * number)
                member.serve(wanted)
            time.sleep(0.01)
        switch.close()

    ready = threading.Semaphore(0)
    threads = [threading.Thread(target=process, args=(n,), daemon=True) for n in range(3)]
    for thread in threads:
        thread.start()
    for _ in threads:
        assert ready.acquire(timeout=20)
    switch = ModeSwitch(path, default="write")
    agreement = switch.wait(switch.ask("read"), timeout=20, poll=0.02)
    done.set()
    time.sleep(0.05)
    stop.set()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    switch.close()
    assert late == [] and len(agreement.confirmed) == 3


PROCESS = """
import sys
from velopt.reliability.mode_acknowledged import ModeSwitch
member = ModeSwitch(sys.argv[1], default="write", lifetime=60).join("child")
print(member.serving, flush=True)
for _ in sys.stdin:
    wanted = member.beat()
    member.serve(wanted)
    print(member.serving, flush=True)
"""


def test_with_a_real_process(tmp_path):
    path = tmp_path / "mode.sqlite"
    child = subprocess.Popen(
        [sys.executable, "-c", PROCESS, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    switch = ModeSwitch(path, default="write", lifetime=60)
    try:
        assert child.stdout.readline() == "write\n"
        revision = switch.ask("read")
        with pytest.raises(NotAcknowledged, match="child/"):
            switch.wait(revision, timeout=0)
        child.stdin.write("\n")
        child.stdin.flush()
        assert len(switch.wait(revision, timeout=20, poll=0.01).confirmed) == 1
        assert child.stdout.readline() == "read\n"
    finally:
        switch.close()
        child.stdin.close()
        child.stdout.close()
        child.kill()
        child.wait(20)
