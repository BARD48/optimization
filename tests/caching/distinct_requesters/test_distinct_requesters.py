import random
import threading

import pytest

from velopt.caching.distinct_requesters import AdmitAfterDistinct, benchmark


class Time:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def test_random_traces_against_a_list_of_everything():
    pick = random.Random(1)
    for _ in range(20):
        time, history = Time(), []
        needed = pick.randint(2, 4)
        gate = AdmitAfterDistinct(needed, window=20, clock=time)
        for _ in range(400):
            time.now += pick.choice([0, 0, 1, 2, 9])
            key, caller = pick.choice("abc"), pick.choice(["u", "v", "w", "x", "y", None])
            history.append((time.now, key, caller))
            recent = {
                who
                for when, what, who in history
                if what == key and who is not None and time.now - when < 20
            }
            assert gate.admit(key, caller) is (len(recent) >= needed)


def test_one_caller_never_gets_anything_in():
    gate = AdmitAfterDistinct(2)
    for number in range(300):
        assert not gate.admit(f"k{number % 7}", "ann")
    assert gate.admit("k0", "bob")


def test_an_unknown_caller_does_not_count_but_may_profit():
    gate = AdmitAfterDistinct(2)
    assert [gate.admit("k", caller) for caller in (None, "a", None, None, "b", None)] == [
        False,
        False,
        False,
        False,
        True,
        True,
    ]
    assert not gate.admit("other", None) and len(gate) == 1


def test_the_window_is_counted_from_the_last_time_a_caller_asked():
    time = Time()
    gate = AdmitAfterDistinct(2, window=10, clock=time)
    gate.admit("k", "a")
    time.now = 9.0
    gate.admit("k", "a")
    time.now = 18.0
    assert gate.admit("k", "b")
    time.now = 19.0  # a is ten seconds ago
    assert not gate.admit("k", "b")


def test_the_latest_callers_are_kept_when_more_than_needed_ask():
    time = Time()
    gate = AdmitAfterDistinct(2, window=10, clock=time)
    for now, caller in ((0, "a"), (5, "b"), (9, "c")):
        time.now = now
        gate.admit("k", caller)
    time.now = 14.0  # a has expired; b and c have not
    assert gate.admit("k", None)
    time.now = 15.0
    assert not gate.admit("k", None)


def test_the_bound_holds_and_nearly_admitted_keys_survive_a_flood():
    gate = AdmitAfterDistinct(3, max_keys=50)
    for number in range(10):
        gate.admit(f"good {number}", "a")
        gate.admit(f"good {number}", "b")
    for number in range(2_000):
        assert not gate.admit(f"flood {number}", "attacker")
        assert len(gate) <= 50
        assert all(len(callers) <= 3 for group in gate._groups for callers in group.values())
    assert all(gate.admit(f"good {number}", "c") for number in range(10))


def test_expired_keys_take_no_place_once_they_are_touched():
    time = Time()
    gate = AdmitAfterDistinct(2, window=10, clock=time)
    gate.admit("k", "a")
    time.now = 10.0
    assert not gate.admit("k", None) and len(gate) == 0


def test_neither_keys_nor_callers_are_held():
    gate = AdmitAfterDistinct(2)
    gate.admit("private question", "ann@example.org")
    gate.admit("other question", "ann@example.org")
    held = [
        part for group in gate._groups for key, callers in group.items() for part in (key, *callers)
    ]
    assert len(held) == len(set(held)) == 4  # one caller, two digests
    assert all(isinstance(part, bytes) and len(part) == 16 for part in held)
    again = AdmitAfterDistinct(2)
    again.admit("private question", "ann@example.org")
    assert not set(held) & set(again._groups[0])  # another secret, other digests


def test_parts_cannot_be_shifted_between_key_and_caller():
    gate = AdmitAfterDistinct(2)
    assert not gate.admit("ab", "c")
    assert not gate.admit("a", "bc")
    assert not gate.admit(b"ab", b"x")  # bytes and text are different keys
    assert not gate.admit("ab", "c")
    assert gate.admit("ab", b"c")  # and different callers


def test_threads_count_every_caller_once():
    gate = AdmitAfterDistinct(8)
    start, admitted = threading.Barrier(8), []

    def ask(number):
        start.wait(5)
        for _ in range(200):
            if gate.admit("k", f"caller {number}"):
                admitted.append(number)

    threads = [threading.Thread(target=ask, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    assert admitted and gate.admit("k", None) and len(gate) == 1


@pytest.mark.parametrize("options", [{"needed": 1}, {"window": 0}, {"window": -1}, {"max_keys": 0}])
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        AdmitAfterDistinct(**options)


def test_nothing_private_is_stored_in_the_benchmark():
    requests = benchmark.make(1_000)
    everything, several = (variant.run(requests) for variant in benchmark.SUITE.variants)
    assert everything.answers == several.answers
    assert everything.private > 0 and several.private == 0 and several.stored > 0
