import pytest

from velopt.caching.redo_within_budget import RuleRefresh, baseline


class Decider:
    def __init__(self):
        self.calls = []
        self.broken = set()

    def __call__(self, key, version):
        self.calls.append((key, version))
        if key in self.broken:
            raise OSError("down")
        return (key, version)


def make(keys="abcd", budget=2, **options):
    now = [0.0]
    decide = Decider()
    refresh = RuleRefresh(decide, budget=budget, period=10, clock=lambda: now[0], **options)
    for key in keys:
        refresh.get(key)
    decide.calls.clear()
    return now, decide, refresh


def redone(decide):
    return [key for key, _ in decide.calls]


def test_old_decisions_stay_in_force_and_the_budget_holds():
    now, decide, refresh = make()
    refresh.set_version(2)
    old = refresh.get("c")
    assert (old.value, old.version, old.current) == (("c", 1), 1, False)
    assert refresh.redo() == 2 and refresh.redo() == 0
    assert redone(decide) == ["c", "a"]
    assert refresh.counts() == (2, 2)
    now[0] = 10
    assert refresh.redo() == 2
    assert refresh.counts() == (4, 0)


def test_asked_first_then_strict_then_oldest():
    _now, decide, refresh = make(budget=10, strict=lambda value: value[0] == "d")
    refresh.set_version(2)
    refresh.get("c")
    refresh.get("b")
    refresh.redo()
    assert redone(decide) == ["c", "b", "d", "a"]


def test_a_strict_decision_is_not_served_under_newer_rules():
    now, _decide, refresh = make(budget=1, strict=lambda value: True)
    refresh.set_version(2)
    assert refresh.get("a").value == ("a", 2)
    held = refresh.get("b")
    assert held.withheld and held.value is None and not held.current
    now[0] = 10
    assert refresh.get("b").value == ("b", 2)


def test_newer_rules_during_a_redo():
    _now, decide, refresh = make(budget=10)
    refresh.set_version(2)

    def change(key, version):
        if key == "b" and version == 2:
            refresh.set_version(3)
        return decide(key, version)

    refresh._decide = change
    refresh.redo()
    assert refresh.counts() == (0, 4)
    refresh.redo()
    assert refresh.counts() == (4, 0)
    assert refresh.get("a").value == ("a", 3)


def test_a_failing_decision_stays_old_and_does_not_block_the_others():
    now, decide, refresh = make(budget=2)
    decide.broken = {"a"}
    refresh.set_version(2)
    refresh.get("a")
    assert refresh.redo() == 1
    assert refresh.get("a").value == ("a", 1)
    now[0] = 10
    decide.calls.clear()
    refresh.redo()
    assert redone(decide)[0] == "a"  # asked again since the failure
    with pytest.raises(OSError):
        decide.broken = {"z"}
        refresh.get("z")


def test_progress_can_be_resumed():
    _now, decide, refresh = make()
    refresh.set_version(2)
    refresh.redo()
    again = RuleRefresh(decide, budget=10, period=1, version=2, stored=refresh.export())
    assert again.counts() == (2, 2)
    decide.calls.clear()
    again.redo()
    assert redone(decide) == ["c", "d"]


def test_it_ends_where_dropping_everything_ends():
    _now, _decide, refresh = make(budget=10)
    usual = baseline.DropOnChange(Decider())
    refresh.set_version(2)
    usual.set_version(2)
    refresh.redo()
    for key in "abcd":
        assert refresh.get(key).value == usual.get(key).value


def test_wrong_arguments():
    for options in ({"budget": 0, "period": 1}, {"budget": 1, "period": 0}):
        with pytest.raises(ValueError):
            RuleRefresh(lambda k, v: 0, **options)
    _, _, refresh = make()
    with pytest.raises(ValueError):
        refresh.set_version(1)
