import itertools
import random

import pytest

from velopt.caching.selective_invalidation import Rule, RuleCache, deny_overrides
from velopt.caching.selective_invalidation.baseline import HashedRules

REQUESTS = list(itertools.product("abc", "xyz", range(3)))


def matches(condition, request):
    """``None`` in a condition fits everything."""
    return all(want in (None, have) for want, have in zip(condition, request, strict=True))


class Counting:
    def __init__(self, evaluate=deny_overrides):
        self.requests = []
        self._evaluate = evaluate

    def __call__(self, rules, match, request):
        self.requests.append(request)
        return self._evaluate(rules, match, request)


def make(rules, **options):
    evaluate = options.pop("evaluate", None) or Counting()
    cache = RuleCache(rules, matches, evaluate=evaluate, **options)
    for request in REQUESTS:
        cache.decide(request)
    evaluate.requests.clear()
    return cache, evaluate


def all_right(cache, rules):
    return all(
        cache.decide(request) == deny_overrides(rules, matches, request) for request in REQUESTS
    )


def random_rule(pick, number):
    condition = (
        pick.choice([None, *"abc"]),
        pick.choice([None, *"xyz"]),
        pick.choice([None, 0, 1]),
    )
    return Rule(number, pick.choice(["allow", "deny"]), condition)


def test_random_changes_against_a_full_evaluation():
    pick = random.Random(8)
    evaluated = 0
    for _ in range(10):
        rules = [random_rule(pick, number) for number in range(pick.randrange(6))]
        cache, counting = make(rules)
        for step in range(30):
            for _ in range(pick.choice((0, 1, 1, 2))):
                action = pick.random()
                if action < 0.4 or not rules:
                    rules = [*rules, random_rule(pick, 100 + step * 10 + len(rules))]
                elif action < 0.7:
                    rules = [rule for rule in rules if rule is not pick.choice(rules)]
                else:
                    place = pick.randrange(len(rules))
                    new = random_rule(pick, rules[place].id)
                    rules = [*rules[:place], new, *rules[place + 1 :]]
            pick.shuffle(rules)
            if len({rule.id for rule in rules}) < len(rules):
                continue
            cache.replace(rules)
            assert all_right(cache, rules)
        evaluated += len(counting.requests)
    assert evaluated < 15 * 40 * len(REQUESTS) / 2


BASE = [Rule("a", "allow", ("a", None, None)), Rule("d", "deny", ("a", "x", None))]


@pytest.mark.parametrize(
    ("change", "again"),
    [
        # allowed are a/y and a/z; denied is everything else
        ([*BASE, Rule("n", "deny", ("a", "y", 1))], [("a", "y", 1)]),
        ([*BASE, Rule("n", "deny", ("a", "x", None))], []),  # they are denied anyway
        ([*BASE, Rule("n", "deny", ("b", None, None))], []),
        ([*BASE, Rule("n", "allow", ("b", "y", 1))], [("b", "y", 1)]),
        ([*BASE, Rule("n", "allow", ("a", "y", None))], []),  # they are allowed anyway
        (BASE[:1], [("a", "x", 0), ("a", "x", 1), ("a", "x", 2)]),  # the deny is gone
        (BASE[1:], [("a", y, n) for y in "yz" for n in range(3)]),  # the allow is gone
        (BASE[::-1], []),
        (  # under a new id it counts as one that went and one that came
            [Rule("other", "allow", ("a", None, None)), BASE[1]],
            [("a", y, n) for y in "xyz" for n in range(3)],
        ),
    ],
)
def test_only_what_can_turn_is_made_again(change, again):
    cache, counting = make(BASE)
    assert cache.replace(change) == len(again)
    assert all_right(cache, change)
    assert counting.requests == again


def test_the_usual_way_makes_everything_again():
    counting = Counting()
    cache = HashedRules(BASE, matches, evaluate=counting)
    for request in REQUESTS:
        cache.decide(request)
    assert cache.replace(BASE) == 0
    assert cache.replace([*BASE, Rule("n", "deny", ("nobody", None, None))]) == len(REQUESTS)


def test_a_change_of_an_unknown_kind_forgets_everything():
    def with_exceptions(rules, match, request):
        """An "invert" rule turns the decision around: neither an allow nor a deny."""
        plain = [rule for rule in rules if rule.effect != "invert"]
        turned = sum(match(rule.condition, request) for rule in rules if rule.effect == "invert")
        return deny_overrides(plain, match, request) ^ (turned % 2 == 1)

    cache, counting = make(BASE, evaluate=Counting(with_exceptions))
    inverted = [*BASE, Rule("i", "invert", (None, "x", None))]
    for rules in (inverted, BASE):  # when it comes and when it goes
        assert cache.replace(rules) == len(REQUESTS)
        for request in REQUESTS:
            assert cache.decide(request) == with_exceptions(rules, matches, request)
    counting.requests.clear()
    cache.replace(inverted)
    for request in REQUESTS:
        cache.decide(request)
    assert cache.replace([*inverted, Rule("n", "deny", ("b", None, None))]) < len(REQUESTS)


def test_an_unknown_effect_is_an_error_without_an_evaluation_of_your_own():
    cache = RuleCache([Rule(1, "maybe", (None, None, None))], matches)
    with pytest.raises(ValueError, match="unknown effect: 'maybe'"):
        cache.decide(REQUESTS[0])
    assert len(cache) == 0


def test_a_decision_made_under_replaced_rules_is_not_kept():
    rules = [Rule("a", "allow", (None, None, None))]
    cache = None

    def overtaken(present, match, request):
        decision = deny_overrides(present, match, request)
        if len(present) == 1:  # an administrator is quicker
            cache.replace([*rules, Rule("d", "deny", (None, None, None))])
        return decision

    cache = RuleCache(rules, matches, evaluate=overtaken)
    assert cache.decide(REQUESTS[0]) is True
    assert len(cache) == 0
    assert cache.decide(REQUESTS[0]) is False


def test_an_error_while_comparing_forgets_everything_and_uses_the_new_rules():
    cache = RuleCache(BASE, matches)
    for request in REQUESTS:
        cache.decide(request)
    broken = [*BASE, Rule("n", "deny", ("a",))]  # a condition that is too short
    with pytest.raises(ValueError, match="zip"):
        cache.replace(broken)
    assert len(cache) == 0
    cache.replace(BASE)
    assert all_right(cache, BASE)


def test_an_error_in_an_evaluation_is_not_kept():
    calls = []

    def flaky(rules, match, request):
        calls.append(request)
        if len(calls) == 1:
            raise OSError("down")
        return True

    cache = RuleCache([], matches, evaluate=flaky)
    with pytest.raises(OSError):
        cache.decide("r")
    assert cache.decide("r") and cache.decide("r") and len(calls) == 2


def test_the_number_of_decisions_is_bounded():
    cache = RuleCache(BASE, matches, max_decisions=5)
    assert all_right(cache, BASE) and len(cache) == 5
    with pytest.raises(ValueError, match="max_decisions"):
        RuleCache(BASE, matches, max_decisions=0)


def test_no_rules_and_ids_that_occur_twice():
    cache = RuleCache([], matches)
    assert cache.decide(REQUESTS[0]) is False
    with pytest.raises(ValueError, match="two rules have the id 'a'"):
        cache.replace([BASE[0], BASE[0]])
    assert cache.replace([]) == 0 and len(cache) == 1
