import gc
import random
import threading

import pytest

from velopt.measurement.capped_presence import PresenceCounter
from velopt.measurement.capped_presence.baseline import PresenceSet


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_returning_users_count_once(clock):
    counter = PresenceCounter(clock=clock)
    assert counter.presence().count == 0 and counter.presence().exact
    for user in ("ann", "ben", "ann", b"ann", "", ""):
        counter.seen(user)
    presence = counter.presence()
    assert (presence.count, presence.exact, str(presence)) == (3, True, "3")


def test_names_with_odd_characters_are_different_users(clock):
    counter = PresenceCounter(clock=clock)
    names = ["ä", "a\u0308", "a", "A", "\udcff", "x" * 5000, "x" * 5001, "\0", "\0\0"]
    for name in names * 2:
        counter.seen(name)
    assert counter.presence().count == len(names)


def test_exact_up_to_the_cap_and_a_lower_limit_above(clock):
    counter = PresenceCounter(cap=50, clock=clock)
    for number in range(50):
        counter.seen(f"user {number}")
    counter.seen("user 0")  # known, so it does not need a place
    assert counter.presence().exact and counter.presence().count == 50
    counter.seen("one more")
    presence = counter.presence()
    assert not presence.exact and str(presence) == "at least 50"
    for number in range(5000):
        counter.seen(f"attack {number}")
    assert counter.presence().count == 50
    assert all(len(era.digests) <= 50 for era in (counter._older, counter._younger))


def test_the_count_does_not_drop_when_a_window_begins(clock):
    counter = PresenceCounter(window=100, clock=clock)
    for second in range(1000):
        clock.now = 1000.0 + second
        counter.seen(f"user {second % 10}")
        if second >= 10:
            assert counter.presence().count == 10


def test_somebody_is_counted_for_at_least_one_window_and_less_than_two(clock):
    for start in range(0, 200, 7):
        clock.now = 1000.0
        counter = PresenceCounter(window=100, clock=clock)
        clock.now += start
        counter.seen("ann")
        clock.now += 99
        assert counter.presence().count == 1
        clock.now += 102
        assert counter.presence().count == 0


def test_what_the_answer_covers(clock):
    counter = PresenceCounter(window=100, clock=clock)
    covered = []
    for _ in range(9):
        covered.append(counter.presence().covers)
        clock.now += 50
    assert covered == [0, 50, 100, 150, 100, 150, 100, 150, 100]
    clock.now += 100_000  # nobody came, and that is known
    assert counter.presence().covers == 100


@pytest.mark.parametrize("seed", range(4))
def test_random_traffic_agrees_with_an_exact_count(clock, seed):
    pick, visits = random.Random(seed), []
    counter = PresenceCounter(window=60, clock=clock)
    for _ in range(1500):
        clock.now += pick.choice((0, 0.5, 1, 3, 40)) if pick.random() < 0.98 else 150
        if pick.random() < 0.8:
            name = f"user {pick.randrange(40)}"
            visits.append((clock.now, name))
            counter.seen(name)
        presence = counter.presence()
        since = clock.now - presence.covers
        assert presence.exact and presence.covers < 120
        assert presence.count == len({name for moment, name in visits if moment >= since})


def test_no_name_is_kept_and_no_digest_outlives_its_key(clock):
    counter = PresenceCounter(window=100, clock=clock)
    name = "ann.example@example.test"
    counter.seen(name)

    def everything(root):
        found, waiting = {}, [root]
        while waiting:
            item = waiting.pop()
            if id(item) not in found:
                found[id(item)] = item
                if isinstance(item, dict):
                    waiting += [*item, *item.values()]  # the collector leaves out text keys
                elif isinstance(item, (set, list, tuple, type(root))) or hasattr(item, "digests"):
                    waiting += gc.get_referents(item)
        return [item for item in found.values() if isinstance(item, (str, bytes))]

    def holds_name(root):
        return any(
            name in item if isinstance(item, str) else name.encode() in item
            for item in everything(root)
        )

    usual = PresenceSet(clock=clock)
    usual.seen(name)
    assert holds_name(usual)  # the search itself works
    first = set(counter._older.digests)
    assert len(first) == 1 and not holds_name(counter)
    clock.now += 100
    counter.seen(name)
    assert first == counter._older.digests != counter._younger.digests
    clock.now += 100
    counter.presence()
    assert first.isdisjoint(counter._older.digests | counter._younger.digests)


def test_two_counters_make_different_digests(clock):
    one, two = PresenceCounter(clock=clock), PresenceCounter(clock=clock)
    one.seen("ann")
    two.seen("ann")
    assert one._older.digests.isdisjoint(two._older.digests)


def test_threads_do_not_lose_users():
    counter = PresenceCounter()

    def work(first):
        for number in range(first, first + 500):
            counter.seen(f"user {number}")

    threads = [threading.Thread(target=work, args=(n * 250,)) for n in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert counter.presence().count == 1500


def test_wrong_values_are_refused():
    for settings in ({"window": 0}, {"window": float("nan")}, {"cap": 0}):
        with pytest.raises(ValueError, match="window must be above 0"):
            PresenceCounter(**settings)
    for identity in (None, 7):
        with pytest.raises(TypeError):
            PresenceCounter().seen(identity)
