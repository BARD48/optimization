import random

import pytest

from velopt.database import Budget, Use, check_budget
from velopt.database.connection_budget.baseline import check_each_pool


def test_the_sum_is_checked_and_not_each_pool():
    uses = [Use("web", ceiling=10, processes=4, replicas=2, single=1), Use("jobs", ceiling=15)]
    budget = Budget(server=100, reserved=5)
    assert check_each_pool(uses, budget) == []
    (finding,) = check_budget(uses, budget)
    assert (finding.limit, finding.allowed, finding.needed) == ("server", 95, 103)
    assert finding.largest == (("web", 88), ("jobs", 15))


def test_exactly_the_limit_fits_and_one_more_does_not():
    budget = Budget(server=20, reserved=4)
    assert check_budget([Use("a", 16)], budget) == []
    assert check_budget([Use("a", 15, single=1)], budget) == []
    assert check_budget([Use("a", 16, single=1)], budget)[0].needed == 17


def test_each_role_has_its_own_limit():
    uses = [
        Use("web", 10, replicas=3, role="app"),
        Use("jobs", 10, role="app"),
        Use("reader", 8, role="reader"),
        Use("tool", 5),
    ]
    budget = Budget(server=200, roles={"app": 39, "reader": 8, "unused": 0})
    (finding,) = check_budget(uses, budget)
    assert finding.limit == "role app" and finding.needed == 40
    assert finding.largest == (("web", 30), ("jobs", 10))


def test_every_limit_that_can_be_exceeded_is_named_the_server_first():
    uses = [Use("z", 50, role="b"), Use("a", 60, role="a")]
    findings = check_budget(uses, Budget(server=100, roles={"b": 10, "a": 10}))
    assert [finding.limit for finding in findings] == ["server", "role a", "role b"]


def test_only_the_largest_contributors_are_named_in_a_fixed_order():
    uses = [Use(name, count) for name, count in (("d", 5), ("b", 9), ("c", 9), ("a", 1), ("e", 0))]
    budget = Budget(server=10)
    assert check_budget(uses, budget)[0].largest == (("b", 9), ("c", 9), ("d", 5))
    assert check_budget(uses[::-1], budget)[0].largest == (("b", 9), ("c", 9), ("d", 5))
    assert check_budget(uses, budget, name_largest=1)[0].largest == (("b", 9),)
    assert len(check_budget(uses, budget, name_largest=9)[0].largest) == 4  # nobody with zero


def test_a_finding_reads_as_a_sentence():
    (finding,) = check_budget([Use("web", 12)], Budget(server=10, reserved=0))
    assert str(finding) == (
        "server: 12 connections possible, 10 allowed (2 too many); largest: web 12"
    )


def test_nothing_uses_nothing():
    assert check_budget([], Budget(server=10, roles={"app": 0})) == []


def test_the_sum_equals_opening_every_connection():
    pick = random.Random(4)
    for _ in range(50):
        uses = [
            Use(
                str(n),
                pick.randint(0, 9),
                pick.randint(0, 4),
                pick.randint(0, 3),
                pick.randint(0, 2),
            )
            for n in range(pick.randint(0, 5))
        ]
        opened = 0
        for use in uses:
            for _ in range(use.processes * use.replicas):
                opened += use.ceiling + use.single
        findings = check_budget(uses, Budget(server=31, reserved=1))
        assert bool(findings) == (opened > 30)
        assert not findings or findings[0].needed == opened


@pytest.mark.parametrize("part", ["ceiling", "processes", "replicas", "single"])
def test_a_negative_number_is_refused(part):
    with pytest.raises(ValueError, match="web: a number"):
        Use("web", **{"ceiling": 1, part: -1})


def test_a_budget_that_cannot_be_is_refused():
    with pytest.raises(ValueError, match="more connections than are reserved"):
        Budget(server=3)
    with pytest.raises(ValueError, match="negative"):
        Budget(server=10, reserved=-1)
    with pytest.raises(ValueError, match="negative"):
        Budget(server=10, roles={"app": -1})
    with pytest.raises(ValueError, match="used twice: web"):
        check_budget([Use("web", 1), Use("web", 2)], Budget(server=10))
    with pytest.raises(ValueError, match="name_largest"):
        check_budget([], Budget(server=10), name_largest=0)
