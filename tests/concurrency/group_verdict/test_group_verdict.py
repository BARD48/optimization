import math
import random
import sys
import threading

import pytest

from velopt.concurrency.group_verdict import GroupVerdict, MemberVerdict, baseline, most_dissent


class Judge:
    def __init__(self, truth):
        self.truth, self.asked = truth, []

    def __call__(self, member):
        self.asked.append(member)
        return self.truth(member)


def never():
    return 1.0


def always():
    return 0.0


def test_a_uniform_group_needs_only_a_sample():
    judge, group = Judge(lambda _: "keep"), GroupVerdict(pick=random.Random(1).random)
    verdicts = [group.decide(number, judge) for number in range(5000)]
    assert {verdict.value for verdict in verdicts} == {"keep"}
    assert [verdict.judged for verdict in verdicts].count(True) == len(judge.asked) < 5000 * 0.08
    assert not group.withdrawn and len(group.inherited) == 5000 - len(judge.asked)


def test_the_bound_can_ask_for_more_than_the_sample():
    for most_error, needed in ((0.2, 16), (0.1, 35), (0.01, 381)):
        judge = Judge(lambda _: True)
        group = GroupVerdict(sample=3, most_error=most_error, pick=never)
        for number in range(500):
            group.decide(number, judge)
        assert len(judge.asked) == needed
        assert most_dissent(0, needed) <= most_error < most_dissent(0, needed - 1)
    judge, group = Judge(lambda _: True), GroupVerdict(sample=50, most_error=0.5, pick=never)
    for number in range(500):
        group.decide(number, judge)
    assert len(judge.asked) == 50


@pytest.mark.parametrize("judged", [20, 35, 200])
@pytest.mark.parametrize("dissenting", [0, 1, 4])
def test_the_bound_is_a_bound(judged, dissenting):
    """If more than the bound differed, so little dissent would be a rare accident."""
    share = most_dissent(dissenting, judged)
    chance = sum(
        math.comb(judged, k) * share**k * (1 - share) ** (judged - k) for k in range(dissenting + 1)
    )
    assert dissenting / judged < share <= 1 and chance < 0.05
    assert most_dissent(0, 0) == 1.0


def test_a_mixed_group_is_judged_completely():
    pick = random.Random(2)
    truth = [pick.random() < 0.5 for _ in range(1000)]
    judge, group = Judge(truth.__getitem__), GroupVerdict()
    assert [group.decide(n, judge).value for n in range(1000)] == truth
    assert len(judge.asked) == 1000 and group.inherited == []


@pytest.mark.parametrize("seed", range(10))
def test_a_few_that_differ_are_within_the_bound(seed):
    pick = random.Random(seed)
    truth = [pick.random() >= 0.02 for _ in range(3000)]
    judge, group = Judge(truth.__getitem__), GroupVerdict(pick=pick.random)
    wrong = [n for n in range(3000) if group.decide(n, judge).value != truth[n]]
    assert len(wrong) / 3000 <= 0.1
    assert not set(wrong) & set(judge.asked)  # what was judged is right


def test_members_that_were_judged_are_never_overruled():
    judge = Judge(lambda n: "odd one" if n == 7 else "usual")
    group = GroupVerdict(sample=10, most_error=0.3, pick=never)
    for number in range(200):
        group.decide(number, judge)
    asked = len(judge.asked)
    again = group.decide(7, judge)
    assert again == MemberVerdict("odd one", True, "judged before") and len(judge.asked) == asked
    assert group.record(7, "usual").value == "odd one"
    assert group.decide(150, judge).value == "usual"


def test_a_change_is_noticed_and_the_verdict_withdrawn():
    judge = Judge(lambda n: n < 500)
    group = GroupVerdict(contradictions=2, pick=random.Random(3).random)
    for number in range(500):
        assert group.decide(number, judge).value is True
    assert not group.withdrawn
    noticed = next(n for n in range(500, 5000) if group.decide(n, judge) and group.withdrawn)
    assert noticed < 700
    inherited = group.inherited
    assert any(n >= 500 for n in inherited)
    for number in inherited:
        verdict = group.decide(number, judge)
        assert verdict.judged and verdict.value == (number < 500)
        assert "withdrawn" in verdict.reason
    assert group.inherited == [] and group.lookup(4999) is None


def test_it_stays_withdrawn():
    group = GroupVerdict(sample=1, most_error=0.9, contradictions=1, pick=never)
    group.record(0, "a")
    assert group.lookup("x").value == "a"
    group.record(1, "b")
    assert group.withdrawn
    for number in range(2, 500):
        group.record(number, "a")
    assert group.lookup("y") is None


def test_single_contradictions_only_ask_for_more_verdicts():
    group = GroupVerdict(sample=5, most_error=0.1, contradictions=2, pick=never)
    for number in range(40):
        group.record(number, "a")
    assert group.lookup("x") is not None
    group.record(100, "b")
    assert group.lookup("y") is None and not group.withdrawn  # one in 41 is too much for 10 %
    for number in range(200, 260):
        group.record(number, "a")
    assert group.lookup("y").value == "a"
    group.record(101, "b")
    assert not group.withdrawn  # not in a row
    group.record(102, "b")
    assert group.withdrawn


def test_dissent_before_the_group_ever_decided_is_no_withdrawal():
    group = GroupVerdict(sample=5, contradictions=1, pick=never)
    for number in range(10):
        group.record(number, number % 2)
    for number in range(10, 200):
        group.record(number, 0)
    assert not group.withdrawn and group.lookup("x").value == 0


def test_every_verdict_has_a_reason():
    group = GroupVerdict(sample=40, pick=never)
    reasons = [group.decide(n, lambda _: True).reason for n in range(41)]
    assert set(reasons[:40]) == {"judged for the sample"}
    assert reasons[40] == "40 of 40 judged members agree; at most 8.8% may differ"
    checked = GroupVerdict(sample=40, pick=always)
    assert [checked.decide(n, lambda _: True).reason for n in range(41)][40] == "judged as a check"


def test_false_and_none_are_verdicts_like_others():
    for value in (False, None, 0, ""):
        group = GroupVerdict(sample=2, most_error=0.7, pick=never)
        judge = Judge(lambda _, value=value: value)
        assert [group.decide(n, judge).value for n in range(10)] == [value] * 10
        assert len(judge.asked) == 2


def test_an_error_of_the_judge_leaves_no_trace():
    group = GroupVerdict(sample=1, most_error=0.9, pick=never)

    def broken(_):
        raise OSError("judge")

    with pytest.raises(OSError, match="judge"):
        group.decide(1, broken)
    assert group.lookup(1) is None
    assert group.decide(1, lambda _: "a").judged


def test_many_threads_agree_on_one_verdict_for_each_member():
    group, found = GroupVerdict(pick=random.Random(1).random), []
    start = threading.Barrier(8)

    def work(number):
        pick = random.Random(number)
        members = pick.sample(range(400), 400)
        start.wait(10)
        for member in members:
            found.append((member, group.decide(member, lambda _: pick.random())))

    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        threads = [threading.Thread(target=work, args=(number,)) for number in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
    finally:
        sys.setswitchinterval(before)
    assert len(found) == 3200
    assert len({(member, verdict.value) for member, verdict in found}) == 400


def test_the_usual_way_judges_each_member_once():
    judge, every = Judge(lambda n: n % 2), baseline.JudgeAll()
    assert [every.decide(n % 5, judge).value for n in range(10)] == [0, 1, 0, 1, 0] * 2
    assert judge.asked == [0, 1, 2, 3, 4]


@pytest.mark.parametrize(
    "arguments",
    [
        {"sample": 0},
        {"contradictions": 0},
        {"most_error": 0},
        {"most_error": 1},
        {"recheck": 0},
        {"recheck": 1.5},
    ],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must"):
        GroupVerdict(**arguments)
    with pytest.raises(ValueError, match="must hold"):
        most_dissent(3, 2)
