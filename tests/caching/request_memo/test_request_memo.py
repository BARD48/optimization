import asyncio
import contextvars
import gc
import sys
import threading
import weakref

import pytest

from velopt.caching.request_memo import memo, optimized, request_scope


def run(coroutine):
    problems = []

    async def main():
        asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
        result = await asyncio.wait_for(coroutine, 5)
        await settle()
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    result = asyncio.run(main())
    assert problems == [] and not optimized._ending
    return result


async def settle():
    for _ in range(6):
        await asyncio.sleep(0)


def counted():
    """A plain function and the list of its calls."""
    calls = []

    @memo
    def function(*args, **kwargs):
        calls.append((args, kwargs))
        return object()

    return function, calls


def test_once_per_scope_and_each_time_without_one():
    function, calls = counted()
    assert function(1) is not function(1)
    with request_scope():
        first = function(1)
        assert function(1) is first and function(2) is not first
    with request_scope():
        assert function(1) is not first
    assert len(calls) == 5


def test_arguments_that_look_alike_are_kept_apart():
    function, calls = counted()
    different = [
        ((), {}),
        ((1,), {}),
        ((1.0,), {}),
        ((True,), {}),
        ((1, 2), {}),
        ((1,), {"b": 2}),
        ((), {"a": 1, "b": 2}),
        ((), {"a": 2, "b": 1}),
        (("a", 1), {}),
        ((), {"a": 1}),
        ((None,), {}),
    ]
    with request_scope():
        results = [function(*args, **kwargs) for args, kwargs in different]
        assert len({id(result) for result in results}) == len(different) == len(calls)
        assert function(b=2, a=1) is function(a=1, b=2) is results[6]


def test_two_functions_do_not_share():
    (one, _), (two, _) = counted(), counted()
    with request_scope():
        assert one(1) is not two(1)


def test_unhashable_arguments_are_an_error():
    function, calls = counted()
    with request_scope(), pytest.raises(TypeError, match="unhashable"):
        function([1])
    assert calls == []


def test_nested_scopes():
    function, calls = counted()
    with request_scope():
        outer = function(1)
        with request_scope():
            assert function(1) is not outer
        assert function(1) is outer
    assert len(calls) == 2


def test_an_error_is_not_kept():
    calls = []

    @memo
    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("first")
        return "second"

    with request_scope():
        with pytest.raises(OSError, match="first"):
            flaky()
        assert flaky() == flaky() == "second"
    assert len(calls) == 2


def test_results_die_with_the_scope_even_if_it_fails():
    class Result:
        pass

    make = memo(Result)
    with pytest.raises(RuntimeError), request_scope():
        alive = weakref.ref(make())
        assert alive() is not None
        raise RuntimeError
    gc.collect()
    assert alive() is None


def test_generators_are_refused():
    def plain():
        yield 1

    async def asynchronous():
        yield 1

    for function in (plain, asynchronous):
        with pytest.raises(TypeError, match="generator"):
            memo(function)


def test_a_method_and_the_name_of_the_function():
    class Service:
        @memo
        def load(self, key):
            """Load it."""
            return object()

    one, two = Service(), Service()
    with request_scope():
        assert one.load(1) is one.load(1) is not two.load(1)
    assert Service.load.__name__ == "load" and Service.load.__doc__ == "Load it."


class Loader:
    def __init__(self):
        self.calls = 0
        self.cancelled = 0
        self.gate = asyncio.Event()
        self.error = None

        @memo
        async def load(key):
            self.calls += 1
            try:
                await self.gate.wait()
            except asyncio.CancelledError:
                self.cancelled += 1
                raise
            if self.error:
                raise self.error
            return [key]

        self.load = load


def test_tasks_of_a_request_share_and_other_requests_do_not():
    async def scenario():
        loader = Loader()

        async def request():
            with request_scope():
                return await asyncio.gather(*(loader.load("k") for _ in range(5)))

        requests = [asyncio.create_task(request()) for _ in range(3)]
        await settle()
        assert loader.calls == 3
        loader.gate.set()
        results = await asyncio.gather(*requests)
        assert all(len({id(value) for value in result}) == 1 for result in results)
        assert len({id(result[0]) for result in results}) == 3

    run(scenario())


def test_a_finished_result_is_reused_in_the_scope():
    async def scenario():
        loader = Loader()
        loader.gate.set()
        with request_scope():
            assert await loader.load("k") is await loader.load("k")
        assert loader.calls == 1
        await loader.load("k")
        await loader.load("k")
        assert loader.calls == 3

    run(scenario())


def test_an_error_reaches_all_and_the_next_call_runs_again():
    async def scenario():
        loader = Loader()
        loader.error = OSError("down")

        async def caller():
            with pytest.raises(OSError, match="down"):
                await loader.load("k")
            loader.error = None
            return await loader.load("k")

        with request_scope():
            callers = [asyncio.create_task(caller()) for _ in range(4)]
            await settle()
            loader.gate.set()
            assert await asyncio.gather(*callers) == [["k"]] * 4
        assert loader.calls == 2

    run(scenario())


def test_one_caller_may_leave_and_the_last_one_cancels_the_work():
    async def scenario():
        loader = Loader()
        with request_scope():
            callers = [asyncio.create_task(loader.load("k")) for _ in range(3)]
            await settle()
            callers[0].cancel()
            await settle()
            assert callers[0].cancelled() and loader.cancelled == 0
            for caller in callers[1:]:
                caller.cancel()
            await settle()
            assert loader.cancelled == 1
            loader.gate.set()
            assert await loader.load("k") == ["k"] and loader.calls == 2

    run(scenario())


def test_a_task_that_outlives_its_request_uses_no_memory():
    async def scenario():
        loader = Loader()
        go_on = asyncio.Event()

        async def straggler():
            early = await loader.load("k")
            await go_on.wait()
            return early, await loader.load("k"), await loader.load("k")

        loader.gate.set()
        with request_scope():
            task = asyncio.create_task(straggler())
            await settle()
        go_on.set()
        results = await task
        assert len({id(result) for result in results}) == 3 and loader.calls == 3

    run(scenario())


def test_the_end_of_the_scope_does_not_break_work_that_somebody_waits_for():
    async def scenario():
        loader = Loader()
        with request_scope():
            task = asyncio.create_task(loader.load("k"))
            await settle()
        loader.gate.set()
        assert await task == ["k"]

    run(scenario())


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_eager_tasks():
    async def scenario():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        calls = []

        @memo
        async def load():
            calls.append(1)
            if len(calls) == 1:
                raise OSError("first")
            return len(calls)

        with request_scope():
            with pytest.raises(OSError, match="first"):
                await load()
            assert await load() == 2 and await load() == 2

    run(scenario())


def test_threads_of_a_request_compute_once():
    calls, arrived, gate = [], threading.Barrier(5), threading.Event()

    @memo
    def slow():
        calls.append(1)
        assert gate.wait(5)
        return object()

    def work():
        arrived.wait(5)
        return slow()

    async def scenario():
        with request_scope():
            waiting = [asyncio.create_task(asyncio.to_thread(work)) for _ in range(4)]
            await asyncio.to_thread(arrived.wait, 5)
            gate.set()
            return await asyncio.gather(*waiting)

    results = run(scenario())
    assert len({id(result) for result in results}) == 1 and calls == [1]


def test_a_thread_without_the_context_is_outside():
    function, calls = counted()
    with request_scope():
        function(1)
        inside = threading.Thread(target=contextvars.copy_context().run, args=(function, 1))
        outside = threading.Thread(target=function, args=(1,))
        for thread in (inside, outside):
            thread.start()
            thread.join(5)
    assert len(calls) == 2
