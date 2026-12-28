import asyncio
import random

import pytest

from velopt.reliability.item_isolation import baseline, sweep, sweep_async


def run_async(items, work, **options):
    async def awaited(item):
        await asyncio.sleep(0)
        return work(item)

    return asyncio.run(asyncio.wait_for(sweep_async(items, awaited, **options), 10))


both = pytest.mark.parametrize("run", [sweep, run_async])


@both
@pytest.mark.parametrize("seed", range(8))
def test_every_item_is_tried_and_every_failure_counted(run, seed):
    pick = random.Random(seed)
    bad = {n for n in range(300) if pick.random() < pick.choice([0.0, 0.1, 0.6])}
    tried = []

    def work(item):
        tried.append(item)
        if item in bad:
            raise ValueError(f"item {item}")

    report = run(range(300), work, max_in_a_row=None, keep_failures=20, describe=str)
    assert tried == list(range(300))
    assert (report.done, report.failed) == (300 - len(bad), len(bad))
    first = sorted(bad)[:20]
    assert [(f.index, f.item, f.kind, f.message) for f in report.failures] == [
        (n, str(n), "ValueError", f"item {n}") for n in first
    ]
    assert report.ok is (not bad) and report.stopped is False


@both
def test_many_failures_in_a_row_stop_the_sweep(run):
    tried = []

    def work(item):
        tried.append(item)
        if item >= 50 or item % 4:  # three of four fail, then all
            raise OSError("down")

    report = run(range(10_000), work, max_in_a_row=5)
    assert report.stopped and tried[-1] == 53 and report.done + report.failed == 54


def test_the_rest_of_a_generator_is_not_taken_after_a_stop():
    source = iter(range(100))
    report = sweep(source, lambda item: 1 / 0, max_in_a_row=3)
    assert report.failed == 3 and next(source) == 3


@both
@pytest.mark.parametrize(
    "error", [MemoryError(), ExceptionGroup("both", [ValueError(), MemoryError()])]
)
def test_lack_of_memory_is_not_an_items_fault(run, error):
    tried = []

    def work(item):
        tried.append(item)
        raise error

    with pytest.raises(type(error)):
        run(range(5), work)
    assert tried == [0]


@pytest.mark.parametrize("error", [KeyboardInterrupt, SystemExit, GeneratorExit])
def test_what_ends_the_process_goes_through(error):
    def work(item):
        raise error

    with pytest.raises(error):
        sweep(range(5), work)


def test_cancellation_ends_an_async_sweep_during_its_item():
    async def main():
        started, tried = asyncio.Event(), []

        async def work(item):
            tried.append(item)
            if item == 2:
                started.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(sweep_async(range(10), work))
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert tried == [0, 1, 2]
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())


@both
def test_an_error_of_the_source_is_not_an_items_failure(run):
    def source():
        yield 1
        raise ConnectionError("listing broke off")

    with pytest.raises(ConnectionError, match="listing"):
        run(source(), lambda item: None)


@both
def test_items_and_errors_that_cannot_be_printed(run):
    class Odd(Exception):
        def __str__(self):
            raise RuntimeError

    def work(item):
        raise Odd if item else ValueError("x" * 10_000)

    report = run([0, 1], work, describe=lambda item: 1 / 0)
    long, odd = report.failures
    assert long.item == "<not printable: ZeroDivisionError>"
    assert len(long.message) == 200 and long.message.endswith("...")
    assert odd.message == "<not printable: RuntimeError>"


@both
def test_nothing_to_do_and_nothing_kept(run):
    empty = run([], lambda item: None)
    assert (empty.done, empty.failed, empty.failures, empty.ok) == (0, 0, (), True)
    report = run(range(3), lambda item: 1 / 0, keep_failures=0)
    assert report.failed == 3 and report.failures == ()


def test_the_report_equals_the_plain_loops_when_nothing_fails():
    assert sweep(range(7), lambda item: None) == baseline.sweep(range(7), lambda item: None)
    with pytest.raises(ZeroDivisionError):
        baseline.sweep([1, 0, 2], lambda item: 1 / item)


@both
@pytest.mark.parametrize("options", [{"max_in_a_row": 0}, {"keep_failures": -1}])
def test_impossible_settings_are_refused(run, options):
    with pytest.raises(ValueError):
        run([1], lambda item: None, **options)
