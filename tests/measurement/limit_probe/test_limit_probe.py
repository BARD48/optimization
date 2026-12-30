import asyncio
import itertools

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.measurement.limit_probe import (
    ProbeNotAllowed,
    Reply,
    baseline,
    optimized,
    probe_limits,
)
from velopt.measurement.limit_probe.benchmark import TARGET, FakeService, probe


@pytest.mark.parametrize("limit", [1, 2, 3, 4, 7, 8, 31])
def test_a_limit_on_parallel_calls_is_found_exactly(limit):
    service = FakeService(parallel=limit)
    report = probe(service)
    assert (report.kind, report.limit) == ("parallel", limit)
    assert report.calls == service.seen
    assert report.clean_window > limit >= report.clean_parallel
    assert report.scope is None and report.wait is None


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("limit", [2, 3, 10, 31, 32, 33, 64, 100, 255])
def test_a_limit_per_window_is_found_exactly(limit, fixed):
    report = probe(FakeService(per_window=limit, fixed=fixed), budget=2000)
    assert (report.kind, report.limit, report.wait) == ("window", limit, "true")


@pytest.mark.parametrize("offset", [0.0, 17.0, 44.5, 58.0, 59.0, 59.25, 59.5, 59.75])
@pytest.mark.parametrize("limit", [5, 40])
def test_a_row_across_the_border_of_two_windows_does_not_double_the_limit(limit, offset):
    service = FakeService(per_window=limit, fixed=True)

    async def late():
        clock = asyncio.get_running_loop().time
        await asyncio.sleep(-clock() % service.window + offset)
        return await probe_limits(service, TARGET, clock=clock)

    report = run_virtual(late())
    assert (report.kind, report.limit) == ("window", limit)


def test_the_guess_takes_every_limit_for_one_on_parallel_calls():
    def guess(service):
        return run_virtual(baseline.guess_limit(service, TARGET))

    assert guess(FakeService(parallel=5)) == 5
    assert guess(FakeService()) is None
    assert guess(FakeService(per_window=20)) == 5  # 15 of the 20 went into the earlier steps


@pytest.mark.parametrize("per_key", [True, False])
@pytest.mark.parametrize("limits", [{"parallel": 5}, {"per_window": 12}, {"per_window": 70}])
def test_limits_per_key_are_told_from_shared_ones(limits, per_key):
    report = probe(FakeService(**limits, per_key=per_key), keys=("a", "b"))
    assert report.limit == next(iter(limits.values()))
    assert report.scope == ("key" if per_key else "shared")


@pytest.mark.parametrize(
    ("states", "verdict"),
    [(1.0, "true"), (0.5, "too short"), (0.0, "too short"), (2.0, None), (None, None)],
)
def test_the_stated_wait_is_checked(states, verdict):
    # The refusals come early in the window, so twice the wait is more than quiet.
    report = probe(FakeService(per_window=10, states=states))
    if states == 2.0:
        assert report.kind == "unclear" and "longer than quiet" in report.reason
        report = probe(FakeService(per_window=10, states=states), quiet=130)
        verdict = "longer than needed"
    assert (report.kind, report.limit, report.wait) == ("window", 10, verdict)
    assert (report.stated_wait is None) == (states is None)


def test_both_limits_the_lower_one_is_met_first():
    report = probe(FakeService(parallel=4, per_window=50))
    assert (report.kind, report.limit) == ("parallel", 4)
    report = probe(FakeService(parallel=20, per_window=6))
    assert (report.kind, report.limit) == ("window", 6)


def test_two_limits_close_to_each_other_are_not_guessed_at():
    report = probe(FakeService(parallel=4, per_window=6))
    assert report.kind == "unclear" and "4 passed, then 2" in report.reason


def test_without_a_limit_it_ends_at_the_top():
    service = FakeService()
    report = probe(service, max_parallel=20, max_window=100)
    assert (report.kind, report.limit) == ("none", None)
    assert (report.clean_parallel, report.clean_window) == (20, 100)
    assert service.most == 20  # never more at once than has been asked for
    assert report.calls == service.seen == 1 + 2 + 4 + 8 + 16 + 20 + 40 + 80 + 100


def test_the_steps_are_a_quiet_window_apart():
    began, last_end = [], [0.0]

    async def call(target, key):
        loop = asyncio.get_running_loop()
        if loop.time() - last_end[0] >= 60 or not began:
            began.append(loop.time())
        await asyncio.sleep(1)
        last_end[0] = loop.time()
        return Reply(True)

    async def work():
        clock = asyncio.get_running_loop().time
        return await probe_limits(call, TARGET, max_parallel=4, max_window=16, clock=clock)

    assert run_virtual(work(), strict=True).kind == "none"
    assert len(set(began)) == 5  # 1, 2, 4 at once, then 8 and 16 in a row


@pytest.mark.parametrize("budget", [1, 2, 7, 30, 63, 64, 100, 150, 300])
@pytest.mark.parametrize("service", [{}, {"parallel": 6}, {"per_window": 90}])
def test_the_budget_is_never_exceeded(budget, service):
    made = FakeService(**service)
    report = probe(made, budget=budget, keys=("a", "b"))
    assert made.seen == report.calls <= budget
    if report.kind == "unclear":
        assert "budget" in report.reason


def test_a_service_that_refuses_at_once_is_unclear():
    service = FakeService(parallel=0)
    report = probe(service)
    assert report.kind == "unclear" and "very first" in report.reason and service.seen == 1


def test_a_window_that_cannot_be_filled_is_not_claimed_to_be_free():
    report = probe(FakeService(latency=20.0), max_parallel=2, max_window=64)
    assert report.kind == "none" and report.clean_window == 4
    assert "longer than quiet" in report.reason


@pytest.mark.parametrize(
    "target",
    [
        "https://api.example.test/",
        "http://localhost.example.test/",
        "http://127.0.0.1@example.test/",
        "http://example.test\\@127.0.0.1/",
        "http://10.0.0.5/",
        "http://0.0.0.0:80/",
        "http://[::2]/",
        "http://[::1/",
        "2130706433",
        "",
    ],
)
def test_other_machines_need_an_explicit_permission(target):
    service = FakeService(parallel=2)
    with pytest.raises(ProbeNotAllowed, match="allow_remote=True"):
        run_virtual(probe_limits(service, target))
    assert service.seen == 0


@pytest.mark.parametrize(
    "target", ["localhost:8000", "http://LOCALHOST/x", "http://127.8.9.1/", "http://[::1]:80/"]
)
def test_this_machine_needs_none(target):
    assert optimized._is_this_machine(target)


def test_with_the_permission_the_checked_target_is_the_one_called():
    called = set()

    async def call(target, key):
        called.add(target)
        return Reply(True)

    target = "https://staging.example.test/"
    report = run_virtual(
        probe_limits(call, target, allow_remote=True, max_parallel=1, max_window=1)
    )
    assert report.kind == "none" and called == {target}


def test_an_error_of_a_call_ends_the_probe_and_leaves_nothing_running():
    numbers, ended = itertools.count(1), []

    async def call(target, key):
        number = next(numbers)
        if number == 5:
            raise ConnectionResetError("not a refusal")
        try:
            await asyncio.sleep(number)
        finally:
            ended.append(number)
        return Reply(True)

    async def work():
        with pytest.raises(ConnectionResetError, match="not a refusal"):
            await probe_limits(call, TARGET)
        assert len(asyncio.all_tasks()) == 1
        return sorted(ended)

    assert run_virtual(work(), strict=True) == [1, 2, 3, 4, 6, 7]


def test_cancelling_cancels_the_calls():
    running = set()

    async def call(target, key):
        me = object()
        running.add(me)
        try:
            await asyncio.sleep(1000)
        finally:
            running.remove(me)
        return Reply(True)

    async def work():
        task = asyncio.create_task(probe_limits(call, TARGET))
        await asyncio.sleep(1)
        assert len(running) == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not running and len(asyncio.all_tasks()) == 1

    run_virtual(work(), strict=True)


@pytest.mark.parametrize(
    "options",
    [
        {"keys": ()},
        {"keys": ("a", "a")},
        {"max_parallel": 0},
        {"max_window": 0},
        {"budget": 0},
        {"quiet": -1},
        {"quiet": float("nan")},
    ],
)
def test_impossible_options_are_refused(options):
    with pytest.raises(ValueError, match="must be"):
        probe(FakeService(), **options)
