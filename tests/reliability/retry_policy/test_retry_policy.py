import asyncio
import random
import threading

import pytest

from velopt.reliability.retry_policy import Retry, RetryBudget, Transient
from velopt.reliability.retry_policy.benchmark import SUITE


class World:
    """A clock that only sleeping moves, and a function that follows a script."""

    def __init__(self, *script, costs=0.0):
        self.now = 0.0
        self.waits = []
        self.calls = 0
        self.script = list(script)
        self.costs = costs

    def policy(self, uniform=lambda: 1.0, **options):
        return Retry(clock=lambda: self.now, sleep=self.sleep, uniform=uniform, **options)

    def sleep(self, seconds):
        self.waits.append(seconds)
        self.now += seconds

    def __call__(self):
        self.calls += 1
        self.now += self.costs
        answer = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(answer, BaseException):
            raise answer
        return answer


def notes(caught):
    return " ".join(getattr(caught.value, "__notes__", []))


def test_a_transient_error_is_repeated_until_it_passes():
    world = World(ConnectionError(), Transient(), "fine")
    assert world.policy(base=1).call(world, idempotent=True) == "fine"
    assert world.waits == [1, 2] and world.calls == 3


def test_waits_double_up_to_the_cap_and_attempts_are_limited():
    world = World(ConnectionError("down"))
    with pytest.raises(ConnectionError, match="down") as caught:
        world.policy(attempts=6, base=1, cap=5, total=100).call(world, idempotent=True)
    assert world.waits == [1, 2, 4, 5, 5] and world.calls == 6
    assert "6 attempts" in notes(caught)


def test_waits_are_spread_over_the_whole_range():
    pick, waits = random.Random(3), []
    for _ in range(500):
        world = World(ConnectionError(), "fine")
        world.policy(base=8, uniform=pick.random).call(world, idempotent=True)
        waits += world.waits
    assert 0 <= min(waits) < 0.5 and 7.5 < max(waits) <= 8
    assert 3.5 < sum(waits) / len(waits) < 4.5


@pytest.mark.parametrize("error", [ValueError("bad"), KeyError("x"), OSError("disk")])
def test_a_permanent_error_is_not_repeated(error):
    world = World(error)
    with pytest.raises(type(error)) as caught:
        world.policy().call(world, idempotent=True)
    assert caught.value is error and world.calls == 1 and notes(caught) == ""


def test_a_call_that_is_not_idempotent_happens_once():
    world = World(ConnectionError(), "fine")
    with pytest.raises(ConnectionError) as caught:
        world.policy().call(world, idempotent=False)
    assert world.calls == 1 and "idempotent" in notes(caught)
    with pytest.raises(TypeError):
        world.policy().call(world)  # the caller has to say it


def test_the_hint_of_the_server_is_the_least_wait():
    world = World(Transient(retry_after=7), Transient(retry_after=-5), "fine")
    world.policy(base=1).call(world, idempotent=True)
    assert world.waits == [7 + 1, 0 + 2]
    world = World(Transient(retry_after=7), "fine")
    world.policy(uniform=lambda: 0.0).call(world, idempotent=True)
    assert world.waits == [7]


def test_no_attempt_begins_after_the_total_time():
    world = World(ConnectionError(), costs=3)
    with pytest.raises(ConnectionError) as caught:
        world.policy(attempts=99, total=10, base=1, cap=1).call(world, idempotent=True)
    # Attempts begin at 0, 4 and 8; the next one would begin at 12.
    assert world.calls == 3 and world.now == 11 and "limit of 10" in notes(caught)
    world = World(Transient(retry_after=60), "too late")
    with pytest.raises(Transient):
        world.policy(total=10).call(world, idempotent=True)
    assert world.waits == []  # giving up now is better than waiting first


def test_timeouts_are_limited_apart():
    world = World(ConnectionError(), TimeoutError(), ConnectionError(), TimeoutError(), "never")
    with pytest.raises(TimeoutError) as caught:
        world.policy(attempts=10, timeout_retries=1).call(world, idempotent=True)
    assert world.calls == 4 and "2 attempts timed out" in notes(caught)
    world = World(TimeoutError())
    with pytest.raises(TimeoutError):
        world.policy(attempts=10, timeout_retries=0).call(world, idempotent=True)
    assert world.calls == 1


def test_other_error_classes_can_be_named():
    world = World(LookupError(), "fine")
    policy = world.policy(transient=(LookupError,), timeouts=())
    assert policy.call(world, idempotent=True) == "fine"
    world = World(ConnectionError())
    with pytest.raises(ConnectionError):
        world.policy(transient=(LookupError,)).call(world, idempotent=True)
    assert world.calls == 1


def test_only_the_outer_of_two_layers_repeats():
    world = World(ConnectionError())
    inner, outer = world.policy(attempts=5), world.policy(attempts=3)
    with pytest.raises(ConnectionError) as caught:
        outer.call(lambda: inner.call(world, idempotent=True), idempotent=True)
    assert world.calls == 3 and "outer policy" in notes(caught)
    # Afterwards the inner policy is on its own again.
    world.calls = 0
    with pytest.raises(ConnectionError):
        inner.call(world, idempotent=True)
    assert world.calls == 5


def test_layers_are_recognised_across_tasks_and_threads():
    async def main():
        world = World(ConnectionError())
        policy = world.policy(attempts=3, base=0)

        async def leaf():
            return world()

        async def middle():
            await asyncio.create_task(policy.acall(leaf, idempotent=True))

        with pytest.raises(ConnectionError):
            await policy.acall(middle, idempotent=True)
        assert world.calls == 3
        world.calls = 0

        async def through_a_thread():
            await asyncio.to_thread(policy.call, world, idempotent=True)

        with pytest.raises(ConnectionError):
            await policy.acall(through_a_thread, idempotent=True)
        assert world.calls == 3

    asyncio.run(asyncio.wait_for(main(), 5))


def test_the_budget_limits_retries_to_a_share_of_the_calls():
    budget = RetryBudget(share=0.1, reserve=5)
    calls = 0
    for _ in range(1000):
        world = World(ConnectionError())
        with pytest.raises(ConnectionError) as caught:
            world.policy(attempts=4, budget=budget).call(world, idempotent=True)
        calls += world.calls
    assert 1000 + 95 <= calls <= 1000 + 105  # and not 4000
    assert "budget" in notes(caught)


def test_nested_calls_do_not_touch_the_budget():
    budget = RetryBudget(share=1, reserve=2)
    world = World(ConnectionError(), "fine")
    policy = world.policy(budget=budget)
    policy.call(lambda: policy.call(world, idempotent=True), idempotent=True)
    assert [budget.spend() for _ in range(2)] == [True, False]


def test_an_event_ends_the_waiting():
    stop, calls = threading.Event(), []

    def fails():
        calls.append(1)
        stop.set()
        raise ConnectionError("the last error")

    with pytest.raises(ConnectionError, match="the last error"):
        Retry(base=3600, cap=3600, total=1e9, sleep=stop.wait, uniform=lambda: 1).call(
            fails, idempotent=True
        )
    assert calls == [1]


@pytest.mark.parametrize("where", ["in the call", "in the wait"])
def test_a_cancellation_passes_at_once(where):
    async def main():
        calls, entered = [], asyncio.Event()

        async def request():
            calls.append(1)
            entered.set()
            if where == "in the call":
                await asyncio.Event().wait()
            raise ConnectionError

        policy = Retry(base=3600, cap=3600, total=1e9, uniform=lambda: 1)
        task = asyncio.create_task(policy.acall(request, idempotent=True))
        await entered.wait()
        await asyncio.sleep(0)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert calls == [1]

    asyncio.run(asyncio.wait_for(main(), 5))


def test_coroutines_follow_the_same_rules():
    async def main():
        world = World(ConnectionError(), TimeoutError(), "fine")

        async def request():
            return world()

        assert await world.policy(base=0).acall(request, idempotent=True) == "fine"
        world = World(ValueError())
        with pytest.raises(ValueError):
            await world.policy().acall(request, idempotent=True)
        assert world.calls == 1

    asyncio.run(asyncio.wait_for(main(), 5))


@pytest.mark.parametrize(
    "wrong",
    [{"attempts": 0}, {"total": 0}, {"base": -1}, {"cap": -1}, {"timeout_retries": -1}],
)
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError):
        Retry(**wrong)
    for share, reserve in ((-0.1, 1), (1.1, 1), (0.5, -1)):
        with pytest.raises(ValueError):
            RetryBudget(share, reserve=reserve)


@pytest.mark.parametrize("size", ["small", "medium"])
def test_the_benchmark_shows_less_load_and_smaller_waves(size):
    clients = SUITE.datasets[size]()
    fixed, policy = (variant.run(clients) for variant in SUITE.variants)
    assert SUITE.equivalent(fixed, policy)
    assert policy.calls < fixed.calls and policy.worst < fixed.worst
