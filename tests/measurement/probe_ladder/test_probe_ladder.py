import asyncio
import math

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.probe_ladder import ProbeRefused, Rung, climb_ladder, planned_calls
from velopt.measurement.probe_ladder.benchmark import Case, FakeService, _blocks, _ladder, climb


def by_name(report):
    return {step.name: step for step in report.steps}


def test_the_known_delays_are_recovered():
    service = FakeService()
    report = climb(service, rounds=5)
    steps = by_name(report)
    for name, seconds in service.truth().items():
        assert steps[name].seconds == pytest.approx(seconds), name
    assert steps["realistic call: output"].seconds == pytest.approx(0.1)
    assert steps["smallest work: output"].seconds == pytest.approx(0.002)
    assert report.calls == service.seen == 20 == planned_calls(4, 5)
    assert report.levels == () and report.errors == report.refused == {}


@pytest.mark.parametrize(
    ("service", "queued", "shared"),
    [
        (FakeService(), False, False),
        (FakeService(slots=2), True, False),
        (FakeService(streams=1), False, True),
    ],
)
def test_queueing_is_told_from_sharing(service, queued, shared):
    report = climb(service, rounds=5, parallel=(1, 4))
    one, four = report.levels
    assert (one.parallel, four.parallel) == (1, 4)
    assert (four.queued, four.shared) == (queued, shared)
    assert report.calls == service.seen == planned_calls(4, 5, (1, 4)) == 40


def test_interleaving_keeps_drift_off_a_single_step():
    case = Case(drift=0.01)
    wrong = {}
    for name, found in (("blocks", _blocks(case)), ("ladder", _ladder(case))):
        step = dict(found.steps)["smallest work"]
        wrong[name] = step / dict(found.truth)["smallest work"] - 1
    assert abs(wrong["ladder"]) < 0.15 and wrong["blocks"] > 0.4


def test_a_stage_that_adds_nothing_is_not_separable_and_never_negative():
    async def longer(first):
        await asyncio.sleep(0.02)

    async def shorter(first):  # reuses a connection, so it is faster than the step before
        await asyncio.sleep(0.01)

    async def work():
        rungs = [Rung("a", longer), Rung("b", shorter), Rung("c", shorter)]
        clock = asyncio.get_running_loop().time
        return await climb_ladder(rungs, rounds=5, max_calls=15, clock=clock)

    _, b, c = run_virtual(work()).steps
    assert b.seconds is None and b.difference < 0 and str(b) == "b: not separable"
    assert c.seconds is None


def test_noise_around_zero_is_not_separable():
    delays = iter([0.010, 0.013, 0.011, 0.012, 0.009, 0.014] * 10)

    async def noisy(first):
        await asyncio.sleep(next(delays))

    async def work():
        loop = asyncio.get_running_loop()
        rungs = [Rung("a", noisy), Rung("b", noisy)]
        return await climb_ladder(rungs, rounds=20, max_calls=40, clock=loop.time)

    step = run_virtual(work()).steps[1]
    assert step.seconds is None and step.low <= 0 <= step.high


def test_refusals_errors_and_time_limits_are_counted_and_not_timed():
    calls = []

    async def rough(first):
        calls.append(1)
        match len(calls) % 4:
            case 1:
                raise ProbeRefused
            case 2:
                raise OSError("reset")
            case 3:
                await asyncio.sleep(100)
            case _:
                await asyncio.sleep(0.5)

    async def work():
        clock = asyncio.get_running_loop().time
        return await climb_ladder(
            [Rung("a", rough)], rounds=16, max_calls=16, clock=clock, time_limit=1
        )

    report = run_virtual(work(), strict=True)
    assert report.refused == {"a": 4} and report.errors == {"a": 8}
    assert report.steps[0].seconds == pytest.approx(0.5) and report.calls == 16


def test_too_few_answers_give_no_number():
    async def down(first):
        raise OSError

    report = run_virtual(climb_ladder([Rung("a", down)], rounds=3, parallel=(2,), max_calls=9))
    assert report.steps[0].seconds is None and math.isnan(report.steps[0].difference)
    assert report.errors == {"a": 3, "a x2": 6}
    assert report.levels[1].first is None and not report.levels[1].queued


def test_the_budget_is_checked_before_the_first_call():
    service = FakeService()

    async def work(**options):
        return await climb_ladder(service.rungs(), **{"rounds": 5, "max_calls": 19, **options})

    with pytest.raises(ValueError, match="takes 20 calls"):
        run_virtual(work())
    assert service.seen == 0
    for options in ({"rounds": 2}, {"parallel": (0,)}, {"time_limit": 0}, {"confidence": 1}):
        with pytest.raises(ValueError):
            run_virtual(work(max_calls=1000, **options))
    with pytest.raises(ValueError):
        run_virtual(climb_ladder([], rounds=5, max_calls=10))


def test_cancelling_ends_the_running_calls():
    running = []

    async def slow(first):
        running.append(1)
        try:
            await asyncio.sleep(1000)
        finally:
            running.pop()

    async def work():
        climbing = asyncio.create_task(
            climb_ladder([Rung("a", slow)], rounds=3, parallel=(5,), max_calls=100, seed=1)
        )
        await asyncio.sleep(1)
        climbing.cancel()
        await asyncio.wait({climbing})
        assert climbing.cancelled() and running == []

    run_virtual(work(), strict=True)
