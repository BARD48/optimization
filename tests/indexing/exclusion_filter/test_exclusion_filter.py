import json
import random

import pytest

from velopt.indexing.exclusion_filter import MemberFilter, baseline, choose_filter


def test_every_form_lets_the_same_known_members_pass():
    pick = random.Random(27)
    for _ in range(300):
        universe = [*range(pick.randrange(12)), *([None] if pick.random() < 0.3 else [])]
        allowed = pick.sample(universe, pick.randint(0, len(universe)))
        if pick.random() < 0.2:
            allowed.append("stray")
        usual = baseline.include_filter(allowed, universe)
        for new_members in ("deny", "allow", "either"):
            keep = choose_filter(iter(allowed), iter(universe), new_members=new_members)
            for value in [*universe, *allowed, None]:
                assert keep(value) is usual(value) is (value in allowed)
            assert None not in keep.members


def test_the_shorter_list_is_chosen():
    universe = range(10)
    lengths = []
    for count in range(11):
        keep = choose_filter(range(count), universe, new_members="either")
        lengths.append((keep.kind, len(keep.members)))
    assert lengths == [
        *(("include", count) for count in range(6)),
        *(("exclude", count) for count in (4, 3, 2, 1, 0)),
    ]


@pytest.mark.parametrize("count", [0, 1, 9, 10])
def test_new_members_are_treated_as_asked(count):
    allowed = range(count)
    deny = choose_filter(allowed, range(10), new_members="deny")
    allow = choose_filter(allowed, range(10), new_members="allow")
    assert deny.kind == "include" and not deny(99)
    assert allow.kind == "exclude" and allow(99)


@pytest.mark.parametrize("new_members", ["deny", "allow", "either"])
def test_none_passes_only_if_it_was_allowed(new_members):
    for universe in ([1, 2, 3], [1, 2, 3, None]):
        assert not choose_filter([1, 2, 3], universe, new_members=new_members)(None)
        keep = choose_filter([1, 2, None], universe, new_members=new_members)
        assert keep(None) and keep(1) and not keep(3)


def test_everybody_and_nobody():
    everybody = choose_filter([1, 2], [1, 2], new_members="either")
    assert everybody == MemberFilter("exclude", frozenset(), False)
    nobody = choose_filter([], [1, 2], new_members="either")
    assert nobody == MemberFilter("include", frozenset(), False)
    assert not choose_filter([], [], new_members="either")(1)


def test_the_plain_form_can_be_sent():
    keep = choose_filter([3, 1, 2, None], range(10), new_members="either")
    assert json.loads(json.dumps(keep.as_dict())) == {
        "kind": "include",
        "members": [1, 2, 3],
        "none_passes": True,
    }
    mixed = choose_filter(["a", 1], ["a", 1, 2, 3, 4], new_members="either")
    assert mixed.as_dict()["members"] == ["a", 1]


def test_the_decision_about_new_members_cannot_be_forgotten():
    with pytest.raises(TypeError, match="new_members"):
        choose_filter([1], [1])
    with pytest.raises(ValueError, match="'maybe'"):
        choose_filter([1], [1], new_members="maybe")
