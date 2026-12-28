import random

import pytest

from velopt.indexing.selectivity_choice import AdaptiveLookup, baseline, optimized


def test_both_ways_give_the_newest_items_through_random_changes():
    pick = random.Random(19)
    lookup, model = AdaptiveLookup(), {}
    for _ in range(700):
        action = pick.random()
        identity = pick.choice(list(model)) if model and action < 0.5 else pick.randrange(40)
        if identity in model and action < 0.2:
            lookup.remove(identity)
            del model[identity]
        elif identity in model and action < 0.4:
            lookup.touch(identity)
            model[identity] = model.pop(identity)
        else:
            terms = pick.sample("abcde", pick.randrange(4))
            lookup.put(identity, terms)
            model.pop(identity, None)
            model[identity] = terms
        term, limit = pick.choice("abcdex"), pick.randrange(6)
        expected = [item for item in reversed(model) if term in model[item]][:limit]
        assert lookup.newest(term, limit, path="probe").items == expected
        assert lookup.newest(term, limit, path="scan").items == expected
        chosen = lookup.newest(term, limit)
        assert chosen.items == expected and chosen.path in ("probe", "scan")
        assert len(lookup) == len(model)
        rows = list(model.items())
        assert baseline.ProbedLookup(rows).newest(term, limit) == expected
        assert baseline.ScannedLookup(rows).newest(term, limit) == expected


def test_common_terms_are_scanned_and_rare_ones_probed():
    lookup = AdaptiveLookup(
        (number, ["all"] + ["half"] * (number % 2) + ["rare"] * (number % 500 == 0))
        for number in range(2000)
    )
    facts = {term: lookup.newest(term, 5) for term in ("all", "half", "rare", "none")}
    assert {term: found.path for term, found in facts.items()} == {
        "all": "scan",
        "half": "scan",
        "rare": "probe",
        "none": "probe",
    }
    assert [found.share for found in facts.values()] == [1.0, 0.5, 0.002, 0.0]
    assert lookup.newest("all", 1999).path == "scan"
    assert lookup.newest("half", 1000).path == "probe"


def test_a_scan_reads_no_further_than_the_last_holder(monkeypatch):
    lookup = AdaptiveLookup((number, ["x"] * (number > 95)) for number in range(100))
    asked = []

    class Terms(frozenset):
        def __contains__(self, term):
            asked.append(term)
            return super().__contains__(term)

    lookup._terms = {identity: Terms(terms) for identity, terms in lookup._terms.items()}
    assert lookup.newest("x", 2, path="scan").items == [99, 98] and len(asked) == 2
    asked.clear()
    assert lookup.newest("x", 50, path="scan").items == [99, 98, 97, 96] and len(asked) == 4
    asked.clear()
    assert lookup.newest("y", 50, path="scan").items == [] and asked == []


def test_nothing_is_left_behind():
    lookup = AdaptiveLookup([("a", ["x", "y"])])
    lookup.put("a", ["y", "z"])
    assert set(lookup._holders) == {"y", "z"}
    lookup.remove("a")
    assert lookup._holders == {} == lookup._stamps and len(lookup) == 0
    assert lookup.newest("y", 1) == optimized.NewestFound([], "probe", 0.0)


def test_wrong_calls():
    lookup = AdaptiveLookup([(1, "ab")])
    with pytest.raises(ValueError, match="negative"):
        lookup.newest("a", -1)
    with pytest.raises(ValueError, match="'guess'"):
        lookup.newest("a", 1, path="guess")
    for call in (lookup.touch, lookup.remove):
        with pytest.raises(KeyError):
            call(2)
    assert lookup.newest("a", 1).items == [1]
