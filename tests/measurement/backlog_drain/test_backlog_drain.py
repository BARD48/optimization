import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.backlog_drain import Completion, drain_backlog, drain_rate
from velopt.measurement.backlog_drain.baseline import total_rate
from velopt.measurement.backlog_drain.benchmark import _total, _window, make_run, simulate
from velopt.measurement.backlog_drain.example import main


def at(times):
    return [Completion(number, time) for number, time in enumerate(times)]


@pytest.mark.parametrize("seed", range(12))
def test_the_window_finds_the_capacity_and_the_total_does_not(seed):
    draw = random.Random(seed)
    workers = draw.randint(1, 12)
    lengths = [draw.uniform(0.05, 0.15) for _ in range(100 * workers)]
    run = simulate(workers, lengths, seed=seed)
    found = drain_rate(run.completions, workers=workers)
    assert found.rate == pytest.approx(run.truth, rel=0.05)
    assert found.steady and found.interval is not None
    assert found.interval[0] <= found.rate <= found.interval[1]
    assert total_rate([c.at for c in run.completions], 0.0) < 0.95 * run.truth


def test_jobs_that_end_in_waves_are_counted_exactly():
    waves = [float(wave) for wave in range(1, 26) for _ in range(4)]
    found = drain_rate(at(waves), workers=4)
    assert found.rate == 4.0 and found.drift == 1.0
    assert set(found.segment_rates) == {4.0}


def test_failed_and_repeated_attempts_are_counted_apart():
    done = at([n / 10 for n in range(100)])
    noise = [Completion(5, 7.05), Completion(6, 7.06), Completion("x", 3.0, ok=False)]
    found = drain_rate(done + noise, workers=1)
    assert (found.done, found.failed, found.repeated) == (100, 1, 2)
    assert found.rate == drain_rate(done, workers=1).rate == pytest.approx(10.0)


def test_a_consumer_that_slows_down_is_not_steady():
    times = [float(n) for n in range(100)] + [99.0 + 2 * n for n in range(1, 101)]
    found = drain_rate(at(times), workers=1)
    assert found.drift == pytest.approx(0.5, abs=0.02) and not found.steady


def test_the_interval_is_missing_when_the_window_is_small():
    assert drain_rate(at([float(n) for n in range(40)]), workers=4).interval is None


@pytest.mark.parametrize(
    ("times", "options", "message"),
    [
        (range(29), {}, "need at least 30"),
        (range(79), {"workers": 8}, "need at least 80"),
        (range(100), {"workers": 10, "low": 0.05}, "widen"),
        (range(100), {"workers": 10, "high": 0.95}, "widen"),
        (range(100), {"dry_at": 80.0}, "ran dry"),
        ([1.0] * 100, {}, "takes no time"),
        ([1.0] * 50 + [2.0] * 50, {}, "different completion times"),
        (range(100), {"low": 0.9, "high": 0.1}, "0 < low"),
        ([float("nan")] * 40, {}, "finite"),
    ],
)
def test_runs_that_say_nothing_are_refused(times, options, message):
    with pytest.raises(ValueError, match=message):
        drain_rate(at(map(float, times)), **{"workers": 1, **options})


def test_the_helper_works_off_a_backlog_and_keeps_failures_apart():
    order = []

    async def handle(job):
        order.append(job)
        await asyncio.sleep(0.01)
        if job % 50 == 7:
            raise KeyError(job)

    async def run(seed):
        return await drain_backlog(range(200), handle, workers=4, seed=seed, timeout=100)

    drain = run_virtual(run(3), strict=True)
    first = list(order)
    order.clear()
    run_virtual(run(3), strict=True)
    assert order == first != sorted(first) and sorted(first) == list(range(200))
    assert sorted(number for number, _ in drain.errors) == [7, 57, 107, 157]
    assert sum(not c.ok for c in drain.completions) == 4
    found = drain_rate(drain.completions, workers=4, dry_at=drain.dry_at)
    assert found.rate == pytest.approx(400 * 196 / 200, rel=0.05) and found.failed == 4
    order.clear()
    run_virtual(run(None), strict=True)
    assert order == list(range(200))


def test_the_helper_stops_its_workers_on_timeout_and_cancel():
    running = set()

    async def hang(job):
        running.add(job)
        try:
            await asyncio.sleep(3600)
        finally:
            running.discard(job)

    async def scenario():
        with pytest.raises(TimeoutError):
            await drain_backlog(range(10), hang, workers=3, timeout=5)
        task = asyncio.ensure_future(drain_backlog(range(10), hang, workers=3, timeout=50))
        await asyncio.sleep(1)
        assert len(running) == 3
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run_virtual(scenario(), strict=True)
    assert not running


def test_impossible_settings_of_the_helper():
    async def handle(job):
        return None

    for jobs, options in (([], {}), ([1], {"workers": 0}), ([1], {"timeout": 0})):
        with pytest.raises(ValueError):
            run_virtual(drain_backlog(jobs, handle, **{"workers": 1, "timeout": 1, **options}))


def test_benchmark_and_example(capsys):
    run = make_run(16, 640, long_every=0)
    total, window = _total(run), _window(run)
    assert abs(window.rate / run.truth - 1) < 0.05 < abs(total.rate / run.truth - 1)
    main()
    assert "steady: True" in capsys.readouterr().out
