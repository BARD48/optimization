import asyncio

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.open_loop import LoadResult, run_closed_loop, run_open_loop
from velopt.measurement.open_loop.benchmark import (
    Scenario,
    Server,
    after_each_answer,
    on_schedule,
)

# The virtual clock may fire timers early by one step of the real one, 16 ms at most.
STEP = 0.05


def test_requests_start_when_they_are_due_even_if_nothing_is_answered():
    started = []

    async def work():
        clock = asyncio.get_running_loop().time
        begin = clock()

        async def send(number):
            started.append((number, clock() - begin))
            await asyncio.sleep(1000)

        return await run_open_loop(send, rate=0.5, requests=20, clock=clock)

    result = run_virtual(work(), strict=True)
    assert [number for number, _ in started] == list(range(20))
    assert all(at == pytest.approx(2 * number, abs=STEP) for number, at in started)
    assert result.most_in_flight == 20 and result.latest_start < STEP
    assert result.latencies == pytest.approx([1000] * 20, abs=STEP)
    assert result.seconds == pytest.approx(1038, abs=STEP)


def test_everybody_who_came_during_the_stall_is_in_the_figures():
    scenario = Scenario(requests=300, stall=60.0)
    closed, opened = after_each_answer(scenario), on_schedule(scenario)
    assert sum(latency > 5 for latency in closed.stalled) == 1
    assert sum(latency > 5 for latency in opened.stalled) >= 30
    assert max(opened.stalled) == pytest.approx(max(closed.stalled), abs=2)
    assert closed.p99 < 1.1 and opened.p99 > 50


def test_without_a_stall_both_measure_the_same():
    scenario = Scenario(requests=50, stall=0.0)
    for outcome in (after_each_answer(scenario), on_schedule(scenario)):
        assert outcome.healthy == pytest.approx([1.0] * 50, abs=STEP)


def test_waiting_for_a_place_is_part_of_the_latency():
    async def work():
        clock = asyncio.get_running_loop().time

        async def send(number):
            await asyncio.sleep(10)

        return await run_open_loop(send, rate=1, requests=4, max_in_flight=1, clock=clock)

    result = run_virtual(work(), strict=True)
    assert result.most_in_flight == 1
    assert result.latencies == pytest.approx([10, 19, 28, 37], abs=STEP)
    assert result.latest_start == pytest.approx(27, abs=STEP)


def test_failures_are_counted_and_have_no_latency():
    async def work():
        clock = asyncio.get_running_loop().time

        async def send(number):
            await asyncio.sleep(0.5)
            if number % 5 == 0:
                raise ConnectionError
            if number % 5 == 1:
                raise TimeoutError

        return await run_open_loop(send, rate=10, requests=50, clock=clock)

    result = run_virtual(work(), strict=True)
    assert result.errors == {"ConnectionError": 10, "TimeoutError": 10}
    assert len(result.latencies) == 30


@pytest.mark.parametrize("kind", ["open", "closed"])
def test_cancelling_leaves_no_task_behind(kind):
    ended = []

    async def run():
        before = asyncio.all_tasks()

        async def send(number):
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(number)

        if kind == "open":
            load = run_open_loop(send, rate=100_000, requests=5)
        else:
            load = run_closed_loop(send, callers=5, requests=100)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(load, 0.1)
        assert asyncio.all_tasks() == before

    asyncio.run(asyncio.wait_for(run(), 10))
    assert sorted(ended) == [0, 1, 2, 3, 4]


def test_the_closed_loop_keeps_its_callers_busy():
    async def work():
        clock = asyncio.get_running_loop().time

        async def send(number):
            await asyncio.sleep(1 + number % 2)

        return await run_closed_loop(send, callers=3, requests=30, clock=clock)

    result = run_virtual(work(), strict=True)
    assert len(result.latencies) == 30 and result.most_in_flight == 3
    assert sum(result.latencies) == pytest.approx(45, abs=30 * STEP)
    assert result.seconds < 20


def test_the_closed_loop_hides_the_stall_as_the_usual_script_does():
    async def work():
        clock = asyncio.get_running_loop().time
        server = Server(stall_after=20, stall=60)
        return await run_closed_loop(server.answer, callers=1, requests=200, clock=clock)

    assert run_virtual(work(), strict=True).quantile(0.99) == pytest.approx(1, abs=STEP)


def test_quantiles_are_nearest_rank():
    result = LoadResult(latencies=[5.0, 1.0, 2.0, 4.0, 3.0])
    assert [result.quantile(s) for s in (0, 0.2, 0.5, 0.8, 0.81, 1)] == [1, 1, 3, 4, 5, 5]
    assert LoadResult().quantile(0.5) is None
    with pytest.raises(ValueError, match="share"):
        result.quantile(1.1)


def test_it_works_on_the_real_clock():
    async def send(number):
        await asyncio.sleep(0)

    result = asyncio.run(asyncio.wait_for(run_open_loop(send, rate=1000, requests=30), 10))
    assert len(result.latencies) == 30 and not result.errors
    assert result.seconds >= 29 / 1000
    assert min(result.latencies) >= 0  # no request starts before it is due


@pytest.mark.parametrize(
    "options",
    [
        {"rate": 0, "requests": 1},
        {"rate": 1, "requests": 0},
        {"rate": 1, "requests": 1, "max_in_flight": 0},
    ],
)
def test_wrong_options_are_refused(options):
    async def send(number):
        raise AssertionError("nothing may be sent")

    with pytest.raises(ValueError):
        asyncio.run(run_open_loop(send, **options))
    with pytest.raises(ValueError):
        asyncio.run(run_closed_loop(send, callers=0, requests=1))
