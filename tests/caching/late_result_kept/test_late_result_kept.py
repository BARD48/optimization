import asyncio
import gc
import weakref

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.caching.late_result_kept import LateResults, WorkFailed
from velopt.caching.late_result_kept.baseline import CancelOnTimeout


class Work:
    """Work that waits for ``gate`` and counts how it began and ended."""

    def __init__(self):
        self.value = "done"
        self.error = None
        self.started = self.finished = self.cancelled = 0
        self.gate = asyncio.Event()

    async def __call__(self):
        self.started += 1
        try:
            await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        if self.error:
            raise self.error
        self.finished += 1
        return self.value


async def settle():
    for _ in range(6):
        await asyncio.sleep(0)


def run(scenario):
    """On a loop whose clock jumps to the next timer, so no test really waits."""
    problems = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
        await asyncio.wait_for(scenario(Work()), 10_000)
        await settle()
        assert asyncio.all_tasks() == {asyncio.current_task()}

    run_virtual(main())
    assert problems == []


def results(**options):
    options = {"work_limit": 100, "keep_for": 1000, "failure_for": 5, **options}
    return LateResults(clock=asyncio.get_running_loop().time, **options)


def ask(late, work, key="k", *, scope="s", patience=1):
    return late.get(key, work, scope=scope, patience=patience, fallback="later")


def test_the_caller_leaves_and_the_work_is_kept():
    async def scenario(work):
        async with results() as late:
            began = asyncio.get_running_loop().time()
            assert await ask(late, work) == "later"
            assert asyncio.get_running_loop().time() - began == pytest.approx(1)
            assert late.running == 1
            work.gate.set()
            await settle()
            assert late.running == 0
            assert await ask(late, work, patience=0) == "done"
            assert (work.started, work.finished, work.cancelled) == (1, 1, 0)

    run(scenario)


def test_the_next_caller_joins_the_running_work():
    async def scenario(work):
        async with results() as late:
            assert await ask(late, work) == "later"
            callers = [asyncio.create_task(ask(late, work, patience=50)) for _ in range(5)]
            await settle()
            work.gate.set()
            assert await asyncio.gather(*callers) == ["done"] * 5
            assert work.started == 1

    run(scenario)


def test_quick_work_is_answered_like_the_usual_way():
    async def scenario(work):
        work.gate.set()
        async with results() as late:
            usual = CancelOnTimeout()
            for key in "aab":
                assert await ask(late, work, key) == await ask(usual, work, key) == "done"
            assert work.started == 4

    run(scenario)


def test_the_usual_way_never_gets_there():
    async def scenario(work):
        usual = CancelOnTimeout()
        for _ in range(3):
            assert await ask(usual, work) == "later"
        assert (work.started, work.cancelled) == (3, 3)

    run(scenario)


def test_a_cancelled_caller_does_not_stop_the_work():
    async def scenario(work):
        async with results() as late:
            caller = asyncio.create_task(ask(late, work))
            await settle()
            caller.cancel()
            await asyncio.wait({caller})
            assert caller.cancelled() and late.running == 1
            work.gate.set()
            await settle()
            assert await ask(late, work, patience=0) == "done"

    run(scenario)


def test_the_work_has_a_hard_limit_of_its_own():
    async def scenario(work):
        async with results(work_limit=20) as late:
            assert await ask(late, work) == "later"
            with pytest.raises(WorkFailed, match="TimeoutError") as caught:
                await ask(late, work, patience=50)
            assert isinstance(caught.value.__cause__, TimeoutError)
            assert work.cancelled == 1 and late.running == 0

    run(scenario)


def test_a_failure_is_remembered_briefly():
    async def scenario(work):
        async with results() as late:
            assert await ask(late, work) == "later"
            work.error = ConnectionError("no route")
            work.gate.set()
            await settle()
            for _ in range(3):
                with pytest.raises(WorkFailed, match="ConnectionError: no route"):
                    await ask(late, work)
            assert work.started == 1
            await asyncio.sleep(5)
            work.error = None
            assert await ask(late, work) == "done" and work.started == 2

    run(scenario)


@pytest.mark.parametrize("patience", [0, 1])
def test_late_and_punctual_values_are_checked_alike(patience):
    async def scenario(work):
        checked = []

        def valid(value):
            checked.append(value)
            return value != "broken"

        async with results(valid=valid) as late:
            work.value = "broken"
            caller = asyncio.create_task(ask(late, work, patience=patience))
            await settle()
            work.gate.set()
            if patience:
                with pytest.raises(WorkFailed, match="not valid"):
                    await caller
            else:
                assert await caller == "later"
            await settle()
            with pytest.raises(WorkFailed, match="not valid"):
                await ask(late, work)
            assert checked == ["broken"]
            await asyncio.sleep(5)
            work.value = "good"
            assert await ask(late, work) == "good" and checked == ["broken", "good"]

    run(scenario)


def test_an_error_of_the_check_is_a_failure():
    async def scenario(work):
        work.gate.set()
        async with results(valid=lambda value: value["pages"] > 0) as late:
            with pytest.raises(WorkFailed, match="TypeError"):
                await ask(late, work)

    run(scenario)


def test_scopes_never_share():
    async def scenario(work):
        work.gate.set()
        other = Work()
        other.value = "theirs"
        other.gate.set()
        async with results() as late:
            assert await ask(late, work, scope="team a") == "done"
            assert await ask(late, other, scope="team b") == "theirs"
            assert await ask(late, other, scope="team a") == "done"
            with pytest.raises(ValueError, match="scope"):
                await ask(late, work, scope=None)

    run(scenario)


def test_the_number_of_works_is_bounded():
    async def scenario(work):
        async with results(max_running=2) as late:
            answers = await asyncio.gather(*(ask(late, work, key) for key in range(6)))
            assert answers == ["later"] * 6 and work.started == late.running == 2
            work.gate.set()
            await settle()
            assert await ask(late, work, 5) == "done" and work.started == 3

    run(scenario)


def test_results_expire_and_their_number_is_bounded():
    async def scenario(work):
        work.gate.set()
        async with results(max_entries=2) as late:
            for key in "abac":  # "b" was not used for longest
                await ask(late, work, key)
            assert work.started == 3
            await ask(late, work, "a")
            assert work.started == 3
            await ask(late, work, "b")
            assert work.started == 4
            await asyncio.sleep(1000)
            await ask(late, work, "b")
            assert work.started == 5

    run(scenario)


def test_none_is_a_result_like_any_other():
    async def scenario(work):
        work.value = None
        work.gate.set()
        async with results() as late:
            assert [await ask(late, work) for _ in range(2)] == [None, None]
            assert work.started == 1

    run(scenario)


def test_closing_cancels_what_still_runs():
    async def scenario(work):
        late = results()
        assert await ask(late, work) == "later"
        waiting = asyncio.create_task(ask(late, work, patience=50))
        await settle()
        await late.aclose()
        assert work.cancelled == 1 and late.running == 0
        for attempt in (waiting, ask(late, work)):
            with pytest.raises(RuntimeError, match="closed"):
                await attempt
        await late.aclose()

    run(scenario)


@pytest.mark.parametrize("in_time", [True, False])
def test_closing_can_wait_for_the_work_for_a_while(in_time):
    async def scenario(work):
        late = results()
        waiting = asyncio.create_task(ask(late, work, patience=50))
        await settle()
        closing = asyncio.create_task(late.aclose(drain=10))
        await asyncio.sleep(9)
        assert not closing.done()
        if in_time:
            work.gate.set()
        await closing
        assert (work.finished, work.cancelled) == ((1, 0) if in_time else (0, 1))
        if in_time:
            assert await waiting == "done"
        else:
            with pytest.raises(RuntimeError, match="closed"):
                await waiting

    run(scenario)


def test_a_cancelled_close_still_stops_the_work():
    async def scenario(work):
        late = results()
        await ask(late, work)
        closing = asyncio.create_task(late.aclose(drain=50))
        await settle()
        closing.cancel()
        await asyncio.wait({closing})
        assert closing.cancelled() and work.cancelled == 1 and late.running == 0

    run(scenario)


def test_a_remembered_failure_does_not_hold_the_objects_of_the_work():
    class Big:
        pass

    async def scenario(work):
        held = []

        async def fails():
            big = Big()
            held.append(weakref.ref(big))
            raise ConnectionError("down")

        async with results() as late:
            with pytest.raises(WorkFailed):
                await ask(late, fails)
            await settle()
            gc.collect()
            assert held[0]() is None

    run(scenario)


@pytest.mark.parametrize(
    "options",
    [
        {"work_limit": 0},
        {"keep_for": 0},
        {"failure_for": -1},
        {"max_running": 0},
        {"max_entries": 0},
    ],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        LateResults(**{"work_limit": 1, "keep_for": 1, **options})


def test_negative_patience_is_refused():
    async def scenario(work):
        async with results() as late:
            with pytest.raises(ValueError, match="patience"):
                await ask(late, work, patience=-1)
            assert work.started == 0

    run(scenario)
