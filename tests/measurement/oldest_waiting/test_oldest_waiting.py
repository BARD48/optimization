import random
import threading

import pytest

from velopt.measurement.oldest_waiting import OldestWaiting
from velopt.measurement.oldest_waiting.baseline import ScannedWaiting


class Clock:
    def __init__(self):
        self.now, self.reads = 1000.0, 0

    def __call__(self):
        self.reads += 1
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_nothing_waits_is_none_and_not_zero(clock):
    waiting = OldestWaiting(clock=clock)
    assert waiting.oldest() is None and waiting.age() is None and len(waiting) == 0
    waiting.add("a")
    assert waiting.age() == 0.0
    waiting.remove("a")
    assert waiting.age() is None


def test_the_oldest_stays_the_oldest_until_it_leaves(clock):
    waiting = OldestWaiting(clock=clock)
    for key in "abc":
        waiting.add(key)
        clock.now += 10.0
    assert waiting.oldest() == ("a", 30.0)
    assert waiting.remove("b") == 20.0  # in the middle
    assert waiting.oldest() == ("a", 30.0)
    assert waiting.remove("a") == 30.0
    assert waiting.oldest() == ("c", 10.0) and len(waiting) == 1


def test_an_unknown_key_was_not_waiting(clock):
    waiting = OldestWaiting(clock=clock)
    waiting.add("a")
    assert waiting.remove("b") is None
    assert waiting.remove("a") == 0.0 and waiting.remove("a") is None


def test_a_key_cannot_wait_twice_and_keeps_its_age(clock):
    waiting = OldestWaiting(clock=clock)
    waiting.add(None)  # any hashable key will do
    clock.now += 5.0
    with pytest.raises(ValueError, match="waiting already"):
        waiting.add(None)
    assert waiting.oldest() == (None, 5.0)


def test_a_key_that_comes_back_starts_again_at_the_end(clock):
    waiting = OldestWaiting(clock=clock)
    waiting.add("a")
    clock.now += 1.0
    waiting.add("b")
    waiting.remove("a")
    clock.now += 1.0
    waiting.add("a")
    clock.now += 1.0
    assert waiting.oldest() == ("b", 2.0)


@pytest.mark.parametrize("seed", range(5))
def test_random_traffic_agrees_with_a_search_through_all(clock, seed):
    pick = random.Random(seed)
    fast, slow, present = OldestWaiting(clock=clock), ScannedWaiting(clock=clock), []
    for number in range(2000):
        clock.now += pick.randrange(1, 4)
        if present and pick.random() < 0.5:
            place = pick.choice((0, -1, pick.randrange(len(present))))
            key = present.pop(place)
            assert fast.remove(key) == slow.remove(key)
        else:
            present.append(number)
            fast.add(number)
            slow.add(number)
        assert fast.oldest() == slow.oldest() and len(fast) == len(slow) == len(present)


def test_items_that_arrive_in_the_same_moment_keep_their_order(clock):
    waiting = OldestWaiting(clock=clock)
    for key in range(5):
        waiting.add(key)
    order = []
    while len(waiting):
        order.append(waiting.oldest()[0])
        waiting.remove(order[-1])
    assert order == [0, 1, 2, 3, 4]


def test_the_first_entry_is_found_without_looking_at_others(clock):
    class Key:
        """Counts how often it is hashed or compared."""

        touched = 0

        def __hash__(self):
            Key.touched += 1
            return id(self) >> 4

        def __eq__(self, other):
            Key.touched += 1
            return self is other

    waiting, keys = OldestWaiting(clock=clock), [Key() for _ in range(5000)]
    for key in keys:
        waiting.add(key)
    for key in keys[:4000]:
        waiting.remove(key)
    Key.touched = clock.reads = 0
    for _ in range(100):
        assert waiting.oldest()[0] is keys[4000]
    # A few times for the first key itself, however many keys there are or were.
    assert Key.touched <= 3 * 100 and clock.reads == 100


def test_threads_add_and_remove_at_the_same_time():
    waiting, errors = OldestWaiting(), []

    def work(name):
        try:
            for number in range(300):
                waiting.add((name, number))
                oldest = waiting.oldest()
                assert oldest is not None and oldest[1] >= 0
                assert waiting.remove((name, number)) >= 0
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert not errors and len(waiting) == 0 and waiting.age() is None
