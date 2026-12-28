import asyncio
import logging
import math
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.judge_cascade import Cascade, StageCounts, baseline


def run(main):
    return run_virtual(main, strict=True)


class Judge:
    """Gives the prepared answer for an item and notes that it was asked."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    async def __call__(self, item):
        self.asked.append(item)
        await asyncio.sleep(0)
        answer = self.answers(item) if callable(self.answers) else self.answers[item]
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.mark.parametrize(
    ("probability", "decides"),
    [
        (0.0, True),
        (0.1999, True),
        (0.2, False),
        (0.5, False),
        (math.nan, False),
        (0.8, False),
        (0.8001, True),
        (1.0, True),
    ],
)
def test_the_cheap_judge_decides_only_outside_of_its_band(probability, decides):
    async def main():
        cheap = Judge({"x": probability})
        expensive = Judge({"x": probability < 0.5})  # the opposite, to tell them apart
        cascade = Cascade(expensive, cheap=cheap, band=(0.2, 0.8))
        verdict = await cascade.judge("x")
        assert expensive.asked == ([] if decides else ["x"])
        assert verdict is ((probability > 0.5) if decides else probability < 0.5)
        assert cascade.counts == StageCounts(cheap=int(decides), expensive=int(not decides))

    run(main())


def test_each_stage_is_asked_only_if_the_one_before_could_not_say():
    async def main():
        cheap, expensive = Judge({"sure": 0.95, "unsure": 0.5}), Judge({"unsure": True})
        rules = {"never": False, "always": True}
        cascade = Cascade(expensive, cheap=cheap, rule=rules.get)
        items = ["never", "always", "sure", "unsure", "sure", "unsure", "never"]
        assert [await cascade.judge(item) for item in items] == [
            False,
            True,
            True,
            True,
            True,
            True,
            False,
        ]
        assert cheap.asked == ["sure", "unsure"] and expensive.asked == ["unsure"]
        assert cascade.counts == StageCounts(rule=3, remembered=2, cheap=1, expensive=1)

    run(main())


@pytest.mark.parametrize("seed", range(4))
def test_the_verdicts_are_those_of_the_expensive_judge_if_the_band_is_wide_enough(seed):
    async def main():
        pick = random.Random(seed)
        items = [round(pick.random(), 2) for _ in range(500)]
        expensive = Judge(lambda item: item > 0.5)
        # The cheap judge is off by less than 0.2, so outside of 0.3 to 0.7 it cannot be wrong.
        cheap = Judge(lambda item: item + pick.uniform(-0.199, 0.199))
        usual = baseline.AlwaysExpensive(expensive)
        expected = [await usual.judge(item) for item in items]
        asked = len(expensive.asked)
        cascade = Cascade(expensive, cheap=cheap, band=(0.3, 0.7), remember=20)
        assert [await cascade.judge(item) for item in items] == expected
        assert asked == usual.counts.expensive == 500
        assert len(expensive.asked) - asked == cascade.counts.expensive < 350
        counts = cascade.counts
        assert counts.remembered + counts.cheap + counts.expensive == 500

    run(main())


def test_the_memory_is_bounded_and_drops_the_least_recently_used():
    async def main():
        expensive = Judge(lambda item: True)
        cascade = Cascade(expensive, remember=2)
        for item in ("a", "b", "a", "c", "a", "b"):
            await cascade.judge(item)
        assert expensive.asked == ["a", "b", "c", "b"]
        assert len(cascade._verdicts) == 2
        cascade = Cascade(expensive, remember=0)
        for _ in range(3):
            await cascade.judge("d")
        assert expensive.asked[4:] == ["d"] * 3

    run(main())


def test_verdicts_are_remembered_under_the_key():
    async def main():
        expensive = Judge(lambda item: len(item["text"]) > 3)
        cascade = Cascade(expensive, key=lambda item: item["text"].lower())
        assert await cascade.judge({"text": "HELLO"}) is True
        assert await cascade.judge({"text": "hello"}) is True
        assert await cascade.judge({"text": "no"}) is False
        assert await cascade.judge({"text": "No"}) is False
        assert len(expensive.asked) == 2

    run(main())


def test_errors_of_the_two_judges(caplog):
    async def main():
        cheap = Judge({"a": OSError("cheap is away"), "b": 0.5})
        expensive = Judge({"a": True, "b": ConnectionError("expensive is away")})
        cascade = Cascade(expensive, cheap=cheap)
        assert await cascade.judge("a") is True
        with pytest.raises(ConnectionError):
            await cascade.judge("b")
        expensive.answers["b"] = False
        assert await cascade.judge("b") is False  # the error was not remembered
        assert cascade.counts == StageCounts(expensive=2, cheap_failed=1)

    with caplog.at_level(logging.WARNING):
        run(main())
    assert "cheap is away" in caplog.text


def test_wrong_arguments():
    for band in ((-0.1, 0.5), (0.5, 1.1), (0.6, 0.4)):
        with pytest.raises(ValueError, match="band"):
            Cascade(print, band=band)
    with pytest.raises(ValueError, match="remember"):
        Cascade(print, remember=-1)
