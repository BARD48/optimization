import random
import threading

import pytest

from velopt.caching.dependency_validation import ChangeLog, DependencyCache
from velopt.caching.dependency_validation.baseline import ClearedAnswers, ExpiringAnswers


class Shop:
    """Orders with a customer and an amount, a log, and answers through a cache."""

    def __init__(self, retention=100, **options):
        self.now = 0.0
        self.orders = {}
        self.log = ChangeLog(retention=retention, clock=lambda: self.now)
        self.cache = DependencyCache(self.log, **options)
        self.computed = []

    def write(self, order, customer, amount):
        self.orders[order] = (customer, amount)
        self.log.record("shop", order, topics=(customer,))

    def delete(self, order):
        customer, _ = self.orders.pop(order)
        self.log.record("shop", order, topics=(customer,), deleted=True)

    def amount(self, order):
        def compute(reads):
            self.computed.append(order)
            reads.item(order)
            return self.orders.get(order, (None, None))[1]

        return self.cache.get("shop", ("amount", order), compute)

    def total(self, customer):
        def compute(reads):
            self.computed.append(customer)
            reads.topic(customer)
            return self.true_total(customer)

        return self.cache.get("shop", ("total", customer), compute)

    def true_total(self, customer):
        return sum(amount for owner, amount in self.orders.values() if owner == customer)


def test_unrelated_changes_do_not_end_an_answer():
    shop = Shop()
    shop.write(1, "ada", 10)
    shop.write(2, "bob", 20)
    assert (shop.amount(1), shop.total("ada")) == (10, 10)
    for amount in range(20):
        shop.write(2, "bob", amount)
        assert (shop.amount(1), shop.total("ada")) == (10, 10)
    assert shop.computed == [1, "ada"]
    assert shop.cache.stats() == {"entries": 2, "hits": 40, "misses": 2, "changed": 0}


def test_every_kind_of_relevant_change_is_noticed():
    shop = Shop()
    shop.write(1, "ada", 10)
    assert shop.total("ada") == shop.amount(1) == 10
    shop.write(1, "ada", 11)
    assert shop.total("ada") == shop.amount(1) == 11
    shop.write(2, "ada", 5)  # new
    assert shop.total("ada") == 16 and shop.amount(1) == 11
    shop.write(2, "bob", 5)  # moved away
    assert (shop.total("ada"), shop.total("bob")) == (11, 5)
    shop.write(2, "ada", 5)  # and back
    assert (shop.total("ada"), shop.total("bob")) == (16, 0)
    shop.delete(1)
    assert shop.total("ada") == 5 and shop.amount(1) is None
    shop.write(1, "ada", 10)  # created again as it was at first
    assert shop.total("ada") == 15 and shop.amount(1) == 10


def test_an_answer_about_something_missing_ends_when_it_is_created():
    shop = Shop()
    shop.write(1, "ada", 10)
    assert shop.amount(7) is None and shop.amount(7) is None
    assert shop.computed == [7]
    shop.write(7, "bob", 3)
    assert shop.amount(7) == 3


def test_an_item_that_moves_twice_is_noticed_in_all_three_sets():
    shop = Shop()
    shop.write(1, "a", 1)
    assert [shop.total(name) for name in "abc"] == [1, 0, 0]
    shop.write(1, "b", 1)
    shop.write(1, "c", 1)
    assert [shop.total(name) for name in "abc"] == [0, 0, 1]


def test_a_change_during_the_computation_is_not_missed():
    shop = Shop()
    shop.write(1, "ada", 10)

    def overtaken(reads):
        reads.item(1)
        seen = shop.orders[1][1]
        shop.write(1, "ada", 99)
        return seen

    assert shop.cache.get("shop", ("amount", 1), overtaken) == 10
    assert shop.amount(1) == 99


def test_a_slow_computation_does_not_replace_a_newer_answer():
    shop = Shop()
    shop.write(1, "ada", 10)

    def slow(reads):
        reads.item(1)
        seen = shop.orders[1][1]
        shop.write(1, "ada", 99)
        assert shop.amount(1) == 99  # another caller computes and stores meanwhile
        return seen

    assert shop.cache.get("shop", ("amount", 1), slow) == 10
    shop.computed.clear()
    assert shop.amount(1) == 99 and shop.computed == []


def test_forgotten_tombstones_make_older_answers_unverifiable():
    shop = Shop(retention=100)
    shop.write(1, "ada", 10)
    shop.write(2, "bob", 20)
    assert (shop.amount(1), shop.amount(2)) == (10, 20)
    shop.delete(1)
    shop.now = 99
    shop.write(3, "eve", 1)
    assert 1 in shop.log._scopes["shop"].items  # still a tombstone
    shop.now = 100
    shop.write(3, "eve", 2)
    assert 1 not in shop.log._scopes["shop"].items
    shop.computed.clear()
    assert shop.amount(1) is None  # must not be served from before the deletion
    assert shop.amount(2) == 20  # right as well, but nobody could know
    assert shop.computed == [1, 2]
    assert (shop.amount(1), shop.amount(2)) == (None, 20) and shop.computed == [1, 2]


def test_a_forgotten_item_that_comes_back():
    shop = Shop(retention=10)
    shop.write(1, "ada", 10)
    shop.delete(1)
    shop.now = 10
    shop.write(2, "bob", 1)
    assert shop.amount(1) is None
    shop.write(1, "ada", 5)
    assert shop.amount(1) == 5


def test_an_item_that_was_created_again_loses_its_tombstone():
    shop = Shop(retention=10)
    shop.write(1, "ada", 10)
    shop.delete(1)
    shop.write(1, "ada", 11)
    assert shop.amount(1) == 11
    shop.now = 50
    shop.write(2, "bob", 1)
    shop.computed.clear()
    assert shop.amount(1) == 11 and shop.computed == []


def test_scopes_are_independent():
    log = ChangeLog()
    cache = DependencyCache(log)
    calls = []

    def compute(scope):
        def work(reads):
            reads.item(1)
            calls.append(scope)
            return scope

        return work

    for scope in ("a", "b"):
        assert cache.get(scope, "k", compute(scope)) == scope
    log.record("a", 1)
    for scope in ("a", "b"):
        assert cache.get(scope, "k", compute(scope)) == scope
    assert calls == ["a", "b", "a"]
    assert (log.sequence("a"), log.sequence("b")) == (1, 0)


def test_a_log_that_started_over_does_not_confirm_old_answers():
    log = ChangeLog()
    log.record("a", 1)
    assert log.unchanged_since("a", 5, [], []) is None
    assert log.unchanged_since("unknown", 5, [], []) is None
    assert log.unchanged_since("unknown", 0, [1], [2]) == 0


def test_failures_store_nothing_and_none_is_an_answer():
    cache, calls = DependencyCache(ChangeLog()), []
    with pytest.raises(OSError):
        cache.get("s", "k", lambda reads: (_ for _ in ()).throw(OSError()))
    assert cache.stats()["entries"] == 0
    for _ in range(2):
        assert cache.get("s", "k", calls.append) is None
    assert len(calls) == 1


def test_the_number_of_answers_is_bounded():
    shop = Shop(max_entries=3)
    for order in range(5):
        shop.write(order, "ada", order)
        assert shop.amount(order) == order
    assert shop.cache.stats()["entries"] == 3
    shop.computed.clear()
    assert shop.amount(4) == 4 and shop.computed == []
    assert shop.amount(0) == 0 and shop.computed == [0]


def test_random_changes_against_direct_computation():
    pick = random.Random(9)
    for retention in (3, 1000):
        shop = Shop(retention=retention, max_entries=15)
        questions = 0
        for _ in range(3000):
            shop.now += pick.random()
            order, customer = pick.randrange(12), pick.choice("abc")
            action = pick.random()
            if action < 0.15:
                shop.write(order, customer, pick.randrange(50))
            elif action < 0.25 and order in shop.orders:
                shop.delete(order)
            elif action < 0.6:
                questions += 1
                assert shop.total(customer) == shop.true_total(customer)
            else:
                questions += 1
                assert shop.amount(order) == shop.orders.get(order, (None, None))[1]
        assert len(shop.computed) < questions * 0.7


def test_the_usual_ways_are_late_or_wasteful():
    now, orders, computed = [0.0], {1: 10}, []
    expiring = ExpiringAnswers(60, clock=lambda: now[0])
    assert expiring.get("s", 1, lambda: orders[1]) == 10
    orders[1] = 11
    assert expiring.get("s", 1, lambda: orders[1]) == 10
    now[0] = 60
    assert expiring.get("s", 1, lambda: orders[1]) == 11
    cleared = ClearedAnswers()
    for _ in range(3):
        cleared.changed("s")
        cleared.get("s", 1, lambda: computed.append(1))
    assert computed == [1, 1, 1]


def test_wrong_limits_are_refused():
    with pytest.raises(ValueError, match="retention"):
        ChangeLog(retention=0)
    with pytest.raises(ValueError, match="max_entries"):
        DependencyCache(ChangeLog(), max_entries=0)


def test_threads_never_see_an_answer_older_than_their_question():
    log = ChangeLog(retention=60)
    cache = DependencyCache(log, max_entries=4)
    state = dict.fromkeys(range(6), 0)
    write, start, wrong = threading.Lock(), threading.Barrier(6), []

    def compute(item):
        def work(reads):
            reads.item(item)
            return state[item]

        return work

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(600):
            item = pick.randrange(6)
            if pick.random() < 0.1:
                with write:
                    state[item] += 1
                    log.record("s", item)
            with write:  # changes recorded so far must be visible
                before = state[item]
            if cache.get("s", item, compute(item)) < before:
                wrong.append(item)

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []
