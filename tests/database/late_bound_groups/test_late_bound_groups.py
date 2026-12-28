import random
import threading

import pytest

from velopt.database import GroupResolver, TooManyGroups, may_see
from velopt.database.late_bound_groups import baseline
from velopt.database.late_bound_groups.benchmark import SUITE, _expanded, _indexed, _late


def resolver_for(members, **options):
    def direct(identity):
        found = [group for group, names in members.items() if identity in names]
        return found if identity.startswith("u") else None

    def parents(groups):
        return {g: [p for p, names in members.items() if g in names] for g in groups}

    return GroupResolver(direct, parents, **options)


@pytest.mark.parametrize("seed", range(80))
def test_the_same_visibility_as_full_expansion_with_nesting_and_cycles(seed):
    pick = random.Random(seed)
    users = [f"u{n}" for n in range(8)]
    groups = [f"g{n}" for n in range(7)]
    members = {g: set(pick.sample(users + groups, pick.randrange(4))) for g in groups}
    names = users[:2] + groups
    records = {
        key: (
            set(pick.sample(names, pick.randrange(3))),
            set(pick.sample(names, pick.randrange(2))),
        )
        for key in range(20)
    }
    index = baseline.ExpandedIndex(members, records)
    resolver = resolver_for(members)
    for user in users:
        held = resolver.principals(user)
        assert [k for k, rule in records.items() if may_see(held, *rule)] == index.visible(user)


def test_a_deny_on_any_level_wins():
    members = {"inner": {"u1"}, "outer": {"inner"}, "open": {"u1"}}
    held = resolver_for(members).principals("u1")
    assert may_see(held, ["open"]) and not may_see(held, ["open"], ["outer"])
    assert not may_see(held, ["u1"], ["u1"]) and not may_see(held, [], [])


def test_an_unknown_identity_sees_nothing():
    resolver = resolver_for({"everyone": {"u1"}})
    held = resolver.principals("stranger")
    assert held == frozenset() and not may_see(held, ["everyone", "stranger"])


def test_above_the_bound_the_caller_is_refused_and_not_cut():
    members = {f"g{n}": {"u1"} for n in range(5)}
    assert len(resolver_for(members, max_groups=5).principals("u1")) == 6
    with pytest.raises(TooManyGroups):
        resolver_for(members, max_groups=4).principals("u1")
    deep = {"g0": {"u1"}, **{f"g{n}": {f"g{n - 1}"} for n in range(1, 50)}}
    with pytest.raises(TooManyGroups):
        resolver_for(deep, max_groups=10, ttl=60).principals("u1")


def test_one_lookup_per_level_of_nesting():
    asked = []
    chain = {"a": ["b"], "b": ["c"], "c": ["a"]}

    def parents(groups):
        asked.append(groups)
        return {g: chain[g] for g in groups}

    assert GroupResolver(lambda _: ["a"], parents).principals("u1") == {"u1", "a", "b", "c"}
    assert len(asked) == 3


def test_a_change_is_seen_after_the_cache_lifetime_and_no_later():
    now = [0.0]
    members = {"g": {"u1"}}
    resolver = resolver_for(members, ttl=10, clock=lambda: now[0])
    assert "g" in resolver.principals("u1")
    members["g"] = set()
    now[0] = 9.9
    assert "g" in resolver.principals("u1")
    now[0] = 10.0
    assert "g" not in resolver.principals("u1")


def test_no_lifetime_means_no_cache_and_invalidate_forgets_at_once():
    members = {"g": {"u1"}, "h": set()}
    fresh, cached = resolver_for(members), resolver_for(members, ttl=1000)
    fresh.principals("u1")
    cached.principals("u1")
    members["g"] = set()
    members["h"] = {"u1"}
    assert fresh.principals("u1") == {"u1", "h"}
    assert cached.principals("u1") == {"u1", "g"}
    cached.invalidate("u1")
    assert cached.principals("u1") == {"u1", "h"}


def test_a_result_read_before_an_invalidate_is_not_cached():
    reading, go_on = threading.Event(), threading.Event()
    groups = ["old"]

    def direct(_):
        found = list(groups)
        reading.set()
        assert go_on.wait(5)
        return found

    resolver = GroupResolver(direct, lambda _: {}, ttl=1000)
    first = threading.Thread(target=resolver.principals, args=("u1",))
    first.start()
    assert reading.wait(5)
    groups[:] = ["new"]
    resolver.invalidate()
    go_on.set()
    first.join(5)
    assert not first.is_alive()
    assert resolver.principals("u1") == {"u1", "new"}


def test_the_cache_is_bounded_and_a_failed_load_is_not_kept():
    loads = []

    def direct(identity):
        loads.append(identity)
        if identity == "bad" and loads.count("bad") == 1:
            raise OSError("down")
        return []

    resolver = GroupResolver(direct, lambda _: {}, ttl=1000, max_cached=2)
    with pytest.raises(OSError):
        resolver.principals("bad")
    resolver.principals("bad")
    for identity in ("a", "b", "bad", "a"):
        resolver.principals(identity)
    assert loads == ["bad", "bad", "a", "b", "bad", "a"]


def test_the_variants_agree_and_the_benchmark_can_run_twice():
    data = SUITE.datasets["small"]()
    indexed = _indexed(data)
    first, again, late = _expanded(indexed), _expanded(indexed), _late(data)
    assert first == again and first.results == late.results and first.rewritten > 0


def test_bad_settings_are_refused():
    for options in ({"ttl": -1}, {"max_groups": -1}, {"max_cached": 0}):
        with pytest.raises(ValueError):
            GroupResolver(lambda _: [], lambda _: {}, **options)
