import pytest

from velopt.caching.stable_part_cache import ParityError, StablePartCache, baseline


class Source:
    def __init__(self):
        self.rows = [1]
        self.decided = []
        self.error = None
        self.style = "sum"

    def decide(self, key):
        self.decided.append(key)
        return self.style

    def fresh(self, query):
        if self.error:
            raise self.error
        return tuple(self.rows)

    def make(self, **options):
        return StablePartCache(self.decide, self.fresh, lambda d, f: (d, f), **options)


def test_the_list_is_current_and_the_decision_is_made_once():
    source = Source()
    cache = source.make()
    assert cache.get("k", "q").value == ("sum", (1,))
    source.rows.append(2)
    answer = cache.get("k", "q")
    assert (answer.value, answer.decision_cached, answer.stale) == (("sum", (1, 2)), True, False)
    assert source.decided == ["k"]
    old = baseline.WholeResultCache(source.decide, source.fresh, lambda d, f: (d, f), ttl=60)
    old.get("k", "q")
    source.rows.append(3)
    assert old.get("k", "q") != cache.get("k", "q").value


def test_parity_finds_a_decision_that_depends_on_what_changes():
    source = Source()
    cache = source.make(parity=True)
    cache.get("k", "q")
    assert cache.get("k", "q").decision_cached
    source.style = "count"
    with pytest.raises(ParityError):
        cache.get("k", "q")


def test_expiry_invalidation_and_bound():
    source, now = Source(), [0.0]
    cache = source.make(ttl=10, max_entries=2, clock=lambda: now[0])
    cache.get("a", "q")
    now[0] = 10
    assert not cache.get("a", "q").decision_cached
    cache.invalidate("a")
    assert not cache.get("a", "q").decision_cached
    cache.get("b", "q")
    cache.get("c", "q")
    assert not cache.get("a", "q").decision_cached
    cache.invalidate()
    assert not cache.get("a", "q").decision_cached


def test_a_decision_made_while_invalidated_is_not_kept():
    source = Source()

    def decide(key):
        cache.invalidate(key)
        return "x"

    cache = StablePartCache(decide, source.fresh, lambda d, f: d)
    cache.get("k", "q")
    assert not cache.get("k", "q").decision_cached


def test_an_old_list_only_when_allowed_and_then_marked():
    source = Source()
    cache = source.make()
    cache.get("k", "q")
    source.rows.append(2)
    source.error = ConnectionError("down")
    with pytest.raises(ConnectionError):
        cache.get("k", "q")
    answer = cache.get("k", "q", allow_stale=True)
    assert answer.stale and answer.value == ("sum", (1,))
    with pytest.raises(ConnectionError):
        cache.get("k", "never seen", allow_stale=True)


def test_refused_access_is_never_answered_from_memory():
    source = Source()
    cache = source.make()
    cache.get("k", "q")
    source.error = PermissionError("no longer")
    with pytest.raises(PermissionError):
        cache.get("k", "q", allow_stale=True)
    source.error = ConnectionError("down")
    with pytest.raises(ConnectionError):
        cache.get("k", "q", allow_stale=True)


@pytest.mark.parametrize("options", [{"ttl": 0}, {"max_entries": 0}])
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        Source().make(**options)
