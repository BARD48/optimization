import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.dependency_graph import SKIPPED, GraphError, Step, baseline, run_graph


def run(main):
    return run_virtual(main, strict=True)


def step(log, name, needs=(), seconds=1.0, output=None, cleanup=0.0):
    async def work(*inputs):
        log.append(("start", name))
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            await asyncio.sleep(cleanup)
            log.append(("cancelled", name))
            raise
        log.append(("end", name))
        if isinstance(output, Exception):
            raise output
        return output if output is not None else (name, *inputs)

    return Step(work, tuple(needs))


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("limit", [None, 1, 3])
def test_random_graphs_give_the_outputs_of_the_run_in_series(seed, limit):
    async def main():
        pick, log, names = random.Random(seed), [], [f"n{i}" for i in range(40)]
        steps = {}
        for at, name in enumerate(names):
            needs = pick.sample(names[:at], min(at, pick.randrange(4)))
            output = SKIPPED if pick.random() < 0.05 else at + 1
            steps[name] = step(log, name, needs, pick.choice((0, 0.5, 1, 2)), output)
        shuffled = dict(pick.sample(list(steps.items()), len(steps)))
        expected = await baseline.run_graph(shuffled)
        log.clear()
        outputs = await run_graph(shuffled, limit=limit)
        assert outputs == expected and list(outputs) == list(shuffled)

        ended, running, peak = set(), 0, 0
        for event, name in log:
            running += 1 if event == "start" else -1
            peak = max(peak, running)
            if event == "end":
                ended.add(name)
            else:
                assert set(steps[name].needs) <= ended
        assert limit is None or peak <= limit
        assert len(log) == 2 * len(ended)  # nothing ran twice

    run(main())


def test_it_takes_as_long_as_the_longest_path():
    async def main():
        log, started = [], asyncio.get_running_loop().time()
        await run_graph(
            {
                "d": step(log, "d", "bc"),
                "a": step(log, "a", seconds=1),
                "b": step(log, "b", "a", seconds=5),
                "c": step(log, "c", "a", seconds=2),
                "e": step(log, "e", "c", seconds=1),
            }
        )
        assert asyncio.get_running_loop().time() - started == pytest.approx(7)

    run(main())


def test_inputs_arrive_in_the_order_they_were_named():
    async def main():
        log = []
        steps = {
            "x": step(log, "x", seconds=2),
            "y": step(log, "y", seconds=1),
            "z": step(log, "z", ("y", "x")),
        }
        assert (await run_graph(steps))["z"] == ("z", ("y",), ("x",))

    run(main())


@pytest.mark.parametrize("runner", [run_graph, baseline.run_graph])
def test_a_wrong_graph_starts_nothing(runner):
    async def main():
        log = []
        with pytest.raises(GraphError, match="not there: ghost, nobody"):
            await runner({"a": step(log, "a"), "b": step(log, "b", ("ghost", "a", "nobody"))})
        cycle = {"free": step(log, "free"), "a": step(log, "a", "c"), "c": step(log, "c", "a")}
        with pytest.raises(GraphError, match=r"a -> c -> a|c -> a -> c"):
            await runner(cycle)
        with pytest.raises(GraphError, match="own -> own"):
            await runner({"own": step(log, "own", ("own",))})
        assert log == []

    run(main())


def test_skipping_spreads_and_leaves_the_others_alone():
    async def main():
        log = []
        steps = {
            "off": step(log, "off", output=SKIPPED),
            "on": step(log, "on"),
            "child": step(log, "child", ("on", "off")),
            "grandchild": step(log, "grandchild", ("child",)),
            "other": step(log, "other", ("on",)),
        }
        outputs = await run_graph(steps, limit=1)
        assert [name for name, value in outputs.items() if value is SKIPPED] == [
            "off",
            "child",
            "grandchild",
        ]
        assert outputs["other"] == ("other", ("on",))
        assert {name for _, name in log} == {"off", "on", "other"}

    run(main())


def test_the_first_failure_ends_the_run_after_the_cleanup_of_the_others():
    async def main():
        log = []
        steps = {
            "slow": step(log, "slow", seconds=100, cleanup=3),
            "bad": step(log, "bad", seconds=1, output=LookupError("bad")),
            "also bad": step(log, "also bad", seconds=1, output=LookupError("also bad")),
            "after": step(log, "after", ("bad",)),
            "independent": step(log, "independent", ("quick",)),
            "quick": step(log, "quick", seconds=2),
        }
        with pytest.raises(LookupError, match="bad"):
            await run_graph(steps)
        assert log[-2:] == [("cancelled", "quick"), ("cancelled", "slow")]
        assert ("start", "after") not in log and ("start", "independent") not in log

    run(main())


@pytest.mark.parametrize("times", [1, 2])
def test_a_cancelled_caller_leaves_nothing_running(times):
    async def main():
        log = []
        steps = {name: step(log, name, seconds=100, cleanup=2) for name in "ab"}
        task = asyncio.create_task(run_graph(steps))
        for _ in range(times):
            await asyncio.sleep(1)
            task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sorted(log[-2:]) == [("cancelled", "a"), ("cancelled", "b")]

    run(main())


def test_steps_that_raise_at_once_and_plain_functions_that_return_awaitables():
    async def main():
        def broken():
            raise TypeError("before any await")

        with pytest.raises(TypeError, match="before any"):
            await run_graph({"a": Step(broken)})
        assert await run_graph({"a": Step(lambda: asyncio.sleep(0, 7))}) == {"a": 7}

    run(main())


def test_small_graphs_and_wrong_limits():
    async def main():
        assert await run_graph({}) == {}
        twice = {"a": step([], "a"), "b": step([], "b", ("a", "a"))}
        assert (await run_graph(twice))["b"] == ("b", ("a",), ("a",))
        with pytest.raises(ValueError, match="limit"):
            await run_graph({}, limit=0)

    run(main())
    assert repr(SKIPPED) == "SKIPPED"
