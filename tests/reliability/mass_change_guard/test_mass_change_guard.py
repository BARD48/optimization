import random

import pytest

from velopt.reliability.mass_change_guard import DeletionPolicy, guard_deletions
from velopt.reliability.mass_change_guard.baseline import deletions


def ids(count, prefix="i"):
    return [f"{prefix}{number}" for number in range(count)]


def decide(existing, gone, **options):
    policy = {k: options.pop(k) for k in list(options) if k in DeletionPolicy.__slots__}
    held = ids(existing)
    return guard_deletions(held, held[gone:], DeletionPolicy(**policy), **options)


@pytest.mark.parametrize("seed", range(10))
def test_the_set_is_always_the_difference(seed):
    pick = random.Random(seed)
    universe = ids(200)
    existing = pick.sample(universe, pick.randint(0, 200))
    present = pick.choices(universe, k=pick.randint(0, 200))  # with duplicates and new ones
    decision = guard_deletions(existing, iter(present))
    assert decision.delete == deletions(existing, present) == set(existing) - set(present)
    assert decision.existing == len(existing)


@pytest.mark.parametrize(
    ("existing", "gone", "options", "allowed", "reason"),
    [
        (100, 20, {"max_share": 0.2}, True, "within limits"),
        (100, 21, {"max_share": 0.2}, False, "share"),
        (100, 10, {"max_share": 0.0, "minimum": 10}, True, "within limits"),
        (100, 11, {"max_share": 0.0, "minimum": 10}, False, "share"),
        (10_000, 1000, {}, True, "within limits"),
        (10_000, 1001, {}, False, "count"),
        (10_000, 2000, {"max_count": None}, True, "within limits"),
        (100, 100, {}, False, "share"),
        (100, 100, {"max_share": 1.0}, True, "within limits"),
        (10, 10, {}, True, "within limits"),
        (10, 10, {"minimum": 0}, False, "share"),
        (10, 0, {"minimum": 0, "max_share": 0.0, "max_count": 0}, True, "within limits"),
        (0, 0, {"minimum": 0, "max_share": 0.0}, True, "within limits"),
    ],
)
def test_the_limits_at_their_edges(existing, gone, options, allowed, reason):
    decision = decide(existing, gone, **options)
    assert (decision.allowed, decision.reason) == (allowed, reason)
    assert len(decision.delete) == gone


def test_a_confirmation_is_good_for_exactly_one_set():
    waiting = decide(100, 50)
    assert not waiting.allowed
    assert decide(100, 50, confirmation=waiting.digest).reason == "confirmed"
    assert not decide(100, 51, confirmation=waiting.digest).allowed
    assert not decide(100, 49, confirmation=waiting.digest).allowed
    assert not decide(100, 50, confirmation="").allowed
    # Other items may have been added meanwhile: the deletions are still the same.
    held = [*ids(100), "new"]
    assert guard_deletions(held, held[50:], confirmation=waiting.digest).allowed


def test_a_repeated_observation_counts_only_when_asked_for():
    first = decide(100, 100, confirm_by_repeat=True)
    assert not first.allowed
    again = decide(100, 100, confirm_by_repeat=True, previous=first.digest)
    assert (again.allowed, again.reason) == (True, "seen twice")
    assert not decide(100, 100, previous=first.digest).allowed
    changed = decide(100, 99, confirm_by_repeat=True, previous=first.digest)
    assert not changed.allowed
    assert not decide(100, 100, confirm_by_repeat=True, previous=changed.digest).allowed


def test_the_digest_depends_on_the_set_and_on_nothing_else():
    names = ["b", "a", "ü", "\ud800", ""]
    digests = {guard_deletions(order, []).digest for order in (names, names[::-1], names * 2)}
    assert len(digests) == 1
    different = [["ab", "c"], ["a", "bc"], ["abc"], ["a", "b", "c"], ["1:a"], ["a"], []]
    assert len({guard_deletions(names, []).digest for names in different}) == len(different)


def test_the_text_for_the_log():
    decision = decide(100, 50)
    assert str(decision) == (f"50 of 100 deletions held back (share), digest {decision.digest}")


@pytest.mark.parametrize(
    "options", [{"max_share": -0.1}, {"max_share": 1.1}, {"minimum": -1}, {"max_count": -1}]
)
def test_impossible_policies_are_refused(options):
    with pytest.raises(ValueError):
        DeletionPolicy(**options)
