import asyncio
import contextvars
import sys
import threading

import pytest

from velopt.caching.single_flight import SingleFlight, ThreadSingleFlight


def run(coroutine):
    """Run with a hard limit, and fail if a task is left behind or an exception was not seen."""
    problems = []

    async def main():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _, context: problems.append(context))
        result = await asyncio.wait_for(coroutine, 5)
        for _ in range(3):
            await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        return result

    result = asyncio.run(main())
    assert problems == []
    return result


class Work:
    """A computation that can be held, counted and made to fail."""

    def __init__(self):
        self.runs = 0
        self.cancelled = 0
        self.gate = asyncio.Event()
        self.error = None

    async def __call__(self):
        self.runs += 1
        number = self.runs
        try:
            await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        if self.error:
            raise self.error
        return [number]


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def test_all_callers_get_the_result_of_one_run():
    async def scenario():
        flights, work = SingleFlight(), Work()
        callers = [asyncio.create_task(flights.do("k", work)) for _ in range(30)]
        await settle()
        assert len(flights) == 1
        work.gate.set()
        results = await asyncio.gather(*callers)
        assert work.runs == 1 and all(result is results[0] for result in results)
        assert len(flights) == 0

    run(scenario())


def test_different_keys_do_not_share():
    async def scenario():
        flights, work = SingleFlight(), Work()
        work.gate.set()
        assert await asyncio.gather(*(flights.do(key, work) for key in range(4))) == [
            [1],
            [2],
            [3],
            [4],
        ]

    run(scenario())


def test_an_error_reaches_all_and_the_next_call_runs_again():
    async def scenario():
        flights, work = SingleFlight(), Work()
        work.error = RuntimeError("down")

        async def caller():
            with pytest.raises(RuntimeError, match="down"):
                await flights.do("k", work)
            work.error = None
            return await flights.do("k", work)  # at once, in the same step as the failure

        callers = [asyncio.create_task(caller()) for _ in range(5)]
        await settle()
        work.gate.set()
        assert await asyncio.gather(*callers) == [[2]] * 5
        assert work.runs == 2

    run(scenario())


@pytest.mark.parametrize("leaving", [0, 2])
def test_a_caller_that_leaves_does_not_disturb_the_others(leaving):
    async def scenario():
        flights, work = SingleFlight(), Work()
        callers = [asyncio.create_task(flights.do("k", work)) for _ in range(4)]
        await settle()
        callers[leaving].cancel()
        await settle()
        assert callers[leaving].cancelled() and work.cancelled == 0
        work.gate.set()
        rest = [task for number, task in enumerate(callers) if number != leaving]
        assert await asyncio.gather(*rest) == [[1]] * 3

    run(scenario())


def test_the_last_caller_that_leaves_cancels_the_work():
    async def scenario():
        flights, work = SingleFlight(), Work()
        callers = [asyncio.create_task(flights.do("k", work)) for _ in range(3)]
        await settle()
        for caller in callers:
            caller.cancel()
        await settle()
        assert work.cancelled == 1 and len(flights) == 0 and not flights._ending
        work.gate.set()
        assert await flights.do("k", work) == [2]

    run(scenario())


def test_a_newcomer_does_not_join_work_that_is_being_cancelled():
    async def scenario():
        flights = SingleFlight()
        cleaning, finish = asyncio.Event(), asyncio.Event()

        async def stubborn():
            try:
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await finish.wait()

        async def quick():
            return "fresh"

        first = asyncio.create_task(flights.do("k", stubborn))
        await settle()
        first.cancel()
        await cleaning.wait()
        assert await flights.do("k", quick) == "fresh"
        finish.set()
        await settle()
        assert not flights._ending

    run(scenario())


def test_all_leave_in_the_moment_the_work_fails():
    async def scenario():
        flights, work = SingleFlight(), Work()
        work.error = RuntimeError("nobody hears this")
        callers = [asyncio.create_task(flights.do("k", work)) for _ in range(3)]
        await settle()
        work.gate.set()
        await asyncio.sleep(0)  # the work has failed, its callers have not run yet
        for caller in callers:
            caller.cancel()
        await asyncio.gather(*callers, return_exceptions=True)
        assert len(flights) == 0

    run(scenario())


def test_above_the_limit_callers_compute_for_themselves():
    async def scenario():
        flights, work = SingleFlight(max_flights=2), Work()
        callers = [asyncio.create_task(flights.do(key, work)) for key in (1, 2, 3, 3, 1)]
        await settle()
        assert len(flights) == 2 and work.runs == 4  # key 3 ran twice, key 1 was shared
        work.gate.set()
        await asyncio.gather(*callers)

    run(scenario())


def test_the_work_sees_the_context_of_the_first_caller():
    name = contextvars.ContextVar("name")

    async def scenario():
        flights = SingleFlight()

        async def compute():
            await settle()
            return name.get()

        async def caller(who):
            name.set(who)
            return await flights.do("k", compute)

        assert await asyncio.gather(caller("first"), caller("second")) == ["first", "first"]

    run(scenario())


@pytest.mark.skipif(sys.version_info < (3, 12), reason="eager tasks came with Python 3.12")
def test_eager_tasks_leave_nothing_behind():
    async def scenario():
        asyncio.get_running_loop().set_task_factory(asyncio.eager_task_factory)
        flights, runs = SingleFlight(), []

        async def at_once():
            runs.append(1)
            if len(runs) == 1:
                raise RuntimeError("first")
            return len(runs)

        with pytest.raises(RuntimeError, match="first"):
            await flights.do("k", at_once)
        assert await flights.do("k", at_once) == 2
        assert await flights.do("k", at_once) == 3
        assert len(flights) == 0

    run(scenario())


def test_no_callers_no_keys():
    assert len(SingleFlight()) == len(ThreadSingleFlight()) == 0


@pytest.mark.parametrize("kind", [SingleFlight, ThreadSingleFlight])
def test_a_wrong_limit_is_refused(kind):
    with pytest.raises(ValueError, match="max_flights"):
        kind(max_flights=0)


class Crowd:
    """Threads that call the same key; the computation waits until told to go on."""

    def __init__(self, flights):
        self.flights = flights
        self.runs = 0
        self.started = threading.Event()
        self.gate = threading.Event()
        self.results = []
        self.threads = []
        self.error = None

    def compute(self):
        self.runs += 1
        self.started.set()
        assert self.gate.wait(5)
        if self.error:
            error, self.error = self.error, None
            raise error
        return [self.runs]

    def call(self, **options):
        def work():
            try:
                self.results.append(self.flights.do("k", self.compute, **options))
            except BaseException as error:
                self.results.append(error)

        thread = threading.Thread(target=work, daemon=True)
        self.threads.append(thread)
        thread.start()

    def lead_and_follow(self, followers):
        self.call()
        assert self.started.wait(5)
        future = self.flights._flights["k"]
        for _ in range(followers):
            self.call()
        pause = threading.Event()
        for _ in range(500):  # until every follower really waits for the result
            if len(future._condition._waiters) >= followers:
                return
            pause.wait(0.01)
        raise AssertionError("the followers did not arrive")

    def finish(self):
        self.gate.set()
        for thread in self.threads:
            thread.join(5)
        assert not any(thread.is_alive() for thread in self.threads)


def test_threads_share_one_run():
    crowd = Crowd(ThreadSingleFlight())
    crowd.lead_and_follow(7)
    crowd.finish()
    assert crowd.runs == 1 and crowd.results == [[1]] * 8
    assert all(result is crowd.results[0] for result in crowd.results)
    assert len(crowd.flights) == 0
    assert crowd.flights.do("k", lambda: "again") == "again"


def test_threads_share_an_error_and_forget_it():
    crowd = Crowd(ThreadSingleFlight())
    crowd.error = RuntimeError("down")
    crowd.lead_and_follow(3)
    crowd.finish()
    assert [str(result) for result in crowd.results] == ["down"] * 4 and crowd.runs == 1
    assert crowd.flights.do("k", lambda: "again") == "again"


def test_a_thread_that_gives_up_disturbs_nobody():
    crowd = Crowd(ThreadSingleFlight())
    crowd.lead_and_follow(1)
    with pytest.raises(TimeoutError):
        crowd.flights.do("k", crowd.compute, timeout=0.01)
    crowd.finish()
    assert crowd.results == [[1]] * 2


def test_an_interrupted_leader_hands_over():
    crowd = Crowd(ThreadSingleFlight())
    crowd.error = SystemExit()
    crowd.lead_and_follow(3)
    crowd.finish()
    assert sum(isinstance(result, SystemExit) for result in crowd.results) == 1
    values = [result for result in crowd.results if isinstance(result, list)]
    assert len(values) == 3 and crowd.runs >= 2


def test_a_full_thread_flight_computes_directly():
    flights = ThreadSingleFlight(max_flights=1)
    assert flights.do("a", lambda: flights.do("b", lambda: "inner")) == "inner"
    assert len(flights) == 0
