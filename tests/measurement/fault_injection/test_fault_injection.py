import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.measurement.fault_injection import (
    Fault,
    FaultPlan,
    HangEnded,
    PlanInvalid,
    baseline,
)


def answer(value=b"0123456789"):
    return value


def outcome(function, *arguments):
    try:
        return function(*arguments)
    except Exception as error:
        return type(error)


def test_an_error_hits_the_planned_calls_only():
    with FaultPlan(Fault("p", "error", calls=(2, 4), error=lambda: OSError("full"))) as plan:
        function = plan.wrap("p", answer)
        seen = [outcome(function, n) for n in range(1, 6)]
    assert seen == [1, OSError, 3, OSError, 5]
    assert [(e.call, e.what) for e in plan.effects] == [
        (2, "raised OSError"),
        (4, "raised OSError"),
    ]


def test_a_delay_waits_and_then_answers():
    slept = []
    with FaultPlan(Fault("p", "delay", calls=(1, 3), seconds=7), sleep=slept.append) as plan:
        function = plan.wrap("p", answer)
        assert [function(n) for n in range(3)] == [0, 1, 2]
    assert slept == [7, 7]


@pytest.mark.parametrize(
    ("value", "keep", "expected"),
    [(b"0123456789", 0.5, b"01234"), ("abc", 0, ""), ([1, 2, 3, 4], 0.75, [1, 2, 3])],
)
def test_a_cut_shortens_the_result(value, keep, expected):
    with FaultPlan(Fault("p", "cut", keep=keep)) as plan:
        assert plan.wrap("p", answer)(value) == expected


@pytest.mark.parametrize("value", [b"0123456789", b"\0", "text", "?", True, 0, 2.5])
def test_a_corrupt_result_differs_and_keeps_its_type(value):
    with FaultPlan(Fault("p", "corrupt"), seed=4) as plan:
        spoiled = plan.wrap("p", answer)(value)
    assert spoiled != value and type(spoiled) is type(value)
    if isinstance(value, bytes | str):
        assert len(spoiled) == len(value)


def test_other_types_are_changed_by_the_given_function():
    fault = Fault("p", "corrupt", change=lambda row: {**row, "id": -1})
    with FaultPlan(fault) as plan:
        assert plan.wrap("p", answer)({"id": 5, "x": 1}) == {"id": -1, "x": 1}


@pytest.mark.parametrize(
    ("fault", "value"),
    [
        (Fault("p", "error", calls=(9,)), 1),
        (Fault("p", "cut"), b""),
        (Fault("p", "cut"), 17),
        (Fault("p", "corrupt"), {"no": "easy way"}),
        (Fault("p", "corrupt", change=lambda same: same), 5),
        (Fault("other", "error"), 1),
    ],
)
def test_a_fault_without_an_effect_makes_the_run_invalid(fault, value):
    with pytest.raises(PlanInvalid, match="no effect"), FaultPlan(fault) as plan:
        assert plan.wrap("p", answer)(value) == value
    assert plan.effects == ()


def test_the_message_says_how_often_the_point_was_reached():
    plan = FaultPlan(Fault("p", "error", calls=(3,)), Fault("q", "error"))
    with pytest.raises(PlanInvalid) as caught, plan:
        function = plan.wrap("p", answer)
        function()
        function()
    assert "'p' had no effect (the point was called 2 times)" in str(caught.value)
    assert "'q' had no effect (the point was called 0 times)" in str(caught.value)


def test_two_equal_faults_need_an_effect_each():
    first, second = Fault("p", "corrupt"), Fault("p", "corrupt")
    with FaultPlan(first, second) as plan:
        assert plan.wrap("p", answer)(1) == 3


def test_an_error_of_the_block_is_not_replaced():
    with pytest.raises(KeyError), FaultPlan(Fault("p", "error")):
        raise KeyError("x")


def test_a_hang_ends_at_its_limit():
    with FaultPlan(Fault("p", "hang", seconds=0.02)) as plan:
        with pytest.raises(HangEnded):
            plan.wrap("p", answer)()
        assert issubclass(HangEnded, TimeoutError)


def test_leaving_the_plan_releases_a_hanging_thread():
    with ThreadPoolExecutor(1) as threads:
        with FaultPlan(Fault("p", "hang", seconds=60)) as plan:
            pending = threads.submit(plan.wrap("p", answer))
            end = time.monotonic() + 10
            while not plan.effects:
                assert time.monotonic() < end
                time.sleep(0.001)
            assert not pending.done()
        with pytest.raises(HangEnded):
            pending.result(10)


class Service:
    name = "service"

    def method(self, value):
        return self.name, value

    @staticmethod
    def static(value):
        return value

    @classmethod
    def of_class(cls, value):
        return cls.name, value


class Special(Service):
    pass


@pytest.mark.parametrize("name", ["method", "static", "of_class"])
@pytest.mark.parametrize("kind", [Service, Special])
def test_a_class_is_patched_and_restored(kind, name):
    before, original = dict(vars(kind)), getattr(kind(), name)(1)
    with FaultPlan(Fault(name, "error", calls=(2,))) as plan:
        plan.patch(kind, name)
        assert getattr(kind(), name)(1) == original
        assert outcome(getattr(kind(), name), 1) is ConnectionError
    assert dict(vars(kind)) == before


def test_an_instance_and_a_module_are_restored():
    service, dumps = Service(), json.dumps
    with FaultPlan(Fault("method", "error"), Fault("json", "corrupt")) as plan:
        plan.patch(service, "method")
        plan.patch(json, "dumps", point="json")
        assert outcome(service.method, 1) is ConnectionError
        assert Service().method(1) == ("service", 1)  # another instance is not touched
        assert json.dumps([1]) != "[1]"
    assert vars(service) == {} and json.dumps is dumps


def test_a_block_that_fails_restores_too():
    dumps = json.dumps
    with pytest.raises(KeyError), FaultPlan(Fault("dumps", "error")) as plan:
        plan.patch(json, "dumps")
        plan.patch(json, "dumps")  # twice: undone in reverse order
        raise KeyError("x")
    assert json.dumps is dumps


def test_patching_needs_the_block_and_an_existing_name():
    plan = FaultPlan(Fault("p", "error"))
    with pytest.raises(RuntimeError, match="with block"):
        plan.patch(json, "dumps")
    with pytest.raises(AttributeError), plan:
        plan.patch(json, "no_such_name")
    with pytest.raises(RuntimeError, match="once"), plan:
        pass


def hits(seed, threads):
    with FaultPlan(Fault("p", "error", rate=0.2), seed=seed) as plan:
        function, start = plan.wrap("p", answer), threading.Barrier(threads)

        def work():
            start.wait(10)
            for _ in range(400 // threads):
                outcome(function)

        with ThreadPoolExecutor(threads) as pool:
            for future in [pool.submit(work) for _ in range(threads)]:
                future.result(20)
    return sorted(effect.call for effect in plan.effects)


def test_a_seed_hits_the_same_calls_whatever_the_threads_do():
    assert hits(1, 1) == hits(1, 8) != hits(2, 1)
    assert 40 <= len(hits(1, 1)) <= 130


def test_async_functions_get_every_kind():
    async def fetch():
        await asyncio.sleep(0)
        return b"0123456789"

    async def run():
        with FaultPlan(
            Fault("f", "error", calls=(1,)),
            Fault("f", "delay", calls=(2,), seconds=0.001),
            Fault("f", "hang", calls=(3,), seconds=0.001),
            Fault("f", "cut", calls=(4,)),
            Fault("f", "corrupt", calls=(5,)),
            Fault("f", "hang", calls=(6,), seconds=60),
        ) as plan:
            faulty = plan.wrap("f", fetch)
            with pytest.raises(ConnectionError):
                await faulty()
            assert await faulty() == b"0123456789"
            with pytest.raises(HangEnded):
                await faulty()
            assert await faulty() == b"01234"
            assert len(await faulty()) == 10
            with pytest.raises(TimeoutError):  # the caller's own limit, as in real code
                await asyncio.wait_for(faulty(), 0.01)
        return plan.effects

    effects = asyncio.run(asyncio.wait_for(run(), 10))
    assert [e.call for e in effects] == [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize(
    "options",
    [
        {"kind": "explode"},
        {"kind": "error", "calls": ()},
        {"kind": "error", "calls": (0,)},
        {"kind": "error", "rate": 0},
        {"kind": "error", "rate": 1.5},
        {"kind": "delay"},
        {"kind": "hang"},
        {"kind": "cut", "keep": 1},
    ],
)
def test_impossible_faults_are_refused(options):
    with pytest.raises(ValueError):
        Fault("p", **options)


def test_an_empty_plan_is_refused():
    with pytest.raises(ValueError, match="at least one"):
        FaultPlan()


def test_the_baseline_does_not_notice_that_it_never_failed():
    function = baseline.failing(answer, call=3)
    assert [outcome(function, n) for n in range(4)] == [0, 1, ConnectionError, 3]
    assert baseline.failing(answer, call=3)(1) == 1
