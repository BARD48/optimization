import asyncio
import math
import random
from collections import Counter

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.effort_router import (
    Effort,
    RouteCalibration,
    calibrate_routes,
    choose_effort,
)


def run(main):
    return run_virtual(main, strict=True)


def says(*answer):
    async def decide(request):
        return answer

    return decide


@pytest.mark.parametrize(
    ("answer", "effort", "reason"),
    [
        ((Effort.NONE, 0.8), Effort.NONE, "none"),
        ((Effort.LIGHT, 0.95), Effort.LIGHT, "light"),
        ((1, 1), Effort.LIGHT, "light"),
        ((Effort.DEEP, 0.9), Effort.DEEP, "deep"),
        ((Effort.LIGHT, 0.79), Effort.DEEP, "unsure"),
        ((Effort.NONE, 0.0), Effort.DEEP, "unsure"),
        ((Effort.LIGHT, math.nan), Effort.DEEP, "unsure"),
        ((Effort.LIGHT, None), Effort.DEEP, "failed"),
        ((7, 1.0), Effort.DEEP, "failed"),
        (("light", 1.0), Effort.DEEP, "failed"),
        ((Effort.LIGHT,), Effort.DEEP, "failed"),
    ],
)
def test_only_a_sure_and_proper_decision_spares_effort(answer, effort, reason):
    shares = Counter()
    chosen = run(choose_effort("x", says(*answer), sure=0.8, shares=shares))
    assert chosen is effort and shares == {reason: 1}


def test_a_late_decision_costs_only_its_limit():
    async def main():
        loop, shares, ended = asyncio.get_running_loop(), Counter(), []

        async def slow(request):
            try:
                await asyncio.sleep(60)
            finally:
                ended.append(True)

        async def own_timeout(request):
            raise TimeoutError("of the decision's own call")

        began = loop.time()
        assert await choose_effort("x", slow, limit=0.5, shares=shares) is Effort.DEEP
        assert loop.time() - began == pytest.approx(0.5) and ended == [True]
        assert await choose_effort("x", own_timeout, shares=shares) is Effort.DEEP
        assert shares == {"late": 1, "failed": 1}

    run(main())


def test_a_cancelled_caller_is_not_taken_for_a_failed_decision():
    async def main():
        async def slow(request):
            await asyncio.sleep(60)

        shares = Counter()
        task = asyncio.create_task(choose_effort("x", slow, limit=100, shares=shares))
        await asyncio.sleep(1)
        task.cancel()
        await asyncio.wait([task])
        assert task.cancelled() and not shares

    run(main())


def literal(judged, bound):
    """Try every threshold and keep the lowest that holds."""
    best, most = RouteCalibration(math.inf, 0.0, 0.0), 0
    for sure in sorted({confidence for _, confidence, _ in judged}, reverse=True):
        spared = [
            effort < needed
            for effort, confidence, needed in judged
            if effort < Effort.DEEP and confidence >= sure
        ]
        if sum(spared) > bound * len(judged):
            break
        if len(spared) > most:
            most = len(spared)
            best = RouteCalibration(sure, sum(spared) / len(judged), len(spared) / len(judged))
    return best


@pytest.mark.parametrize("seed", range(20))
def test_the_calibration_keeps_the_bound_and_spares_the_most(seed):
    async def main():
        pick = random.Random(seed)
        judged = [
            (
                Effort(pick.randrange(3)),
                round(pick.random(), 1),
                Effort(pick.choice([0, 0, 1, 1, 2])),
            )
            for _ in range(pick.randint(1, 60))
        ]
        examples = [(number, needed) for number, (_, _, needed) in enumerate(judged)]

        async def decide(number):
            return judged[number][:2]

        for bound in (0.0, 0.05, 0.2, 0.9):
            found = await calibrate_routes(examples, decide, bound=bound)
            assert found == literal(judged, bound)
            assert found.too_little <= bound
            chosen = [
                (await choose_effort(number, decide, sure=found.sure), needed)
                for number, needed in examples
            ]
            assert sum(effort < needed for effort, needed in chosen) <= bound * len(judged)
            spared = sum(effort < Effort.DEEP for effort, _ in chosen)
            assert spared == round(found.spared * len(judged))

    run(main())


def test_failures_in_the_calibration_go_deep_as_they_would_later():
    async def main():
        async def decide(request):
            if request == "breaks":
                raise OSError
            if request == "hangs":
                await asyncio.sleep(100)
            return Effort.LIGHT, 0.7

        examples = [("breaks", Effort.DEEP), ("hangs", Effort.DEEP), ("fine", Effort.LIGHT)]
        found = await calibrate_routes(examples, decide, bound=0)
        assert found == RouteCalibration(0.7, 0.0, 1 / 3)
        always_wrong = [("fine", Effort.DEEP)]
        assert (await calibrate_routes(always_wrong, decide, bound=0)).sure == math.inf
        assert await choose_effort("fine", decide, sure=math.inf) is Effort.DEEP

    run(main())


def test_wrong_arguments():
    with pytest.raises(ValueError, match="limit"):
        run(choose_effort("x", says(Effort.LIGHT, 1), limit=0))
    with pytest.raises(ValueError, match="example"):
        run(calibrate_routes([], says(Effort.LIGHT, 1), bound=0.1))
    with pytest.raises(ValueError, match="bound"):
        run(calibrate_routes([("x", Effort.DEEP)], says(Effort.LIGHT, 1), bound=1))
