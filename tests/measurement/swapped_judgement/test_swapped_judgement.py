import asyncio

import pytest

from velopt.measurement import judge_pair, judge_pairs
from velopt.measurement.swapped_judgement import baseline
from velopt.measurement.swapped_judgement.benchmark import CLEAR, biased, pairs


@pytest.mark.parametrize("seed", range(5))
def test_a_biased_judge_has_no_wrong_wins_when_swapped(seed):
    data = pairs(500, seed)
    tally = judge_pairs(data, biased)
    wrong = [
        (a, b, v.winner)
        for (a, b), v in zip(data, tally.verdicts, strict=True)
        if (v.winner == "a" and a < b) or (v.winner == "b" and b < a)
    ]
    once = baseline.judge_once(data, biased)
    assert wrong == []
    assert any(w == "a" and a < b for (a, b), w in zip(data, once, strict=True))
    for (a, b), verdict in zip(data, tally.verdicts, strict=True):
        if abs(a - b) > CLEAR:
            assert verdict.winner == ("a" if a > b else "b")
    assert tally.wins_a + tally.wins_b + tally.ties + tally.undecided == len(data)
    assert tally.disagreements == tally.ties > 0 and tally.undecided == 0


def test_the_judge_sees_the_two_outputs_in_both_orders_and_nothing_else():
    seen = []

    def judge(*args):
        seen.append(args)
        return "tie"

    assert judge_pair("x", "y", judge).winner == "tie"
    assert seen == [("x", "y"), ("y", "x")]


@pytest.mark.parametrize(
    ("answers", "winner", "disagreed"),
    [
        (("first", "second"), "a", False),
        (("second", "first"), "b", False),
        (("tie", "tie"), "tie", False),
        (("first", "first"), "tie", True),
        (("first", "tie"), "tie", True),
    ],
)
def test_a_side_wins_only_if_both_verdicts_name_it(answers, winner, disagreed):
    replies = iter(answers)
    verdict = judge_pair(1, 2, lambda *_: next(replies))
    assert (verdict.winner, verdict.disagreed) == (winner, disagreed)


@pytest.mark.parametrize("bad", ["First", "", None, "a"])
def test_an_unreadable_verdict_is_undecided_and_not_a_tie(bad):
    replies = iter(["first", bad])
    verdict = judge_pair(1, 2, lambda *_: next(replies))
    assert verdict.winner == "undecided" and not verdict.disagreed and verdict.failures


def test_a_failing_judge_is_asked_both_times_and_is_undecided():
    calls = []

    def judge(*_):
        calls.append(1)
        raise TimeoutError("no answer")

    tally = judge_pairs([(1, 2)], judge)
    assert len(calls) == 2 and tally.undecided == 1 and tally.ties == 0
    assert tally.verdicts[0].failures == ("TimeoutError: no answer",) * 2


def test_cancellation_passes_through():
    def judge(*_):
        raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        judge_pair(1, 2, judge)


def test_no_pairs():
    assert judge_pairs([], biased).verdicts == ()
