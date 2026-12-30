import asyncio
import threading

import pytest

from velopt.reliability.cooldown import Breaker, CoolingDown
from velopt.reliability.cooldown.benchmark import SUITE


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def breaker(clock):
    return Breaker(failures=3, rest=10, clock=clock)


def fail(breaker, key=None, error=ConnectionError):
    with pytest.raises(error), breaker.guard(key):
        raise error


def succeed(breaker, key=None):
    with breaker.guard(key):
        pass


def refused(breaker, key=None):
    with pytest.raises(CoolingDown) as caught, breaker.guard(key):
        pytest.fail("the call must not be made")
    return caught.value.retry_after


def test_failures_in_a_row_open_the_circuit_for_the_rest(breaker, clock):
    for _ in range(3):
        assert breaker.state() == "closed"
        fail(breaker)
    assert breaker.state() == "open" and refused(breaker) == 10
    clock.now += 9
    assert refused(breaker) == 1
    clock.now += 1
    succeed(breaker)
    assert breaker.state() == "closed"
    fail(breaker)
    fail(breaker)
    assert breaker.state() == "closed"  # the count began anew


def test_a_success_starts_the_count_again(breaker):
    for _ in range(5):
        fail(breaker)
        fail(breaker, error=TimeoutError)
        succeed(breaker)
    assert breaker.state() == "closed"


def test_a_failing_probe_starts_a_new_rest(breaker, clock):
    for _ in range(3):
        fail(breaker)
    for _ in range(4):
        clock.now += 10
        fail(breaker)  # one is enough now
        assert refused(breaker) == 10


def test_an_error_that_is_an_answer_counts_as_success(breaker, clock):
    fail(breaker)
    fail(breaker)
    fail(breaker, error=LookupError)
    fail(breaker)
    fail(breaker)
    assert breaker.state() == "closed"
    fail(breaker)
    clock.now += 10
    fail(breaker, error=LookupError)  # the probe was answered
    assert breaker.state() == "closed"


def test_a_cancelled_call_says_nothing(breaker, clock):
    fail(breaker)
    fail(breaker)
    fail(breaker, error=asyncio.CancelledError)
    assert breaker.state() == "closed"
    fail(breaker)
    assert breaker.state() == "open"
    clock.now += 10
    fail(breaker, error=asyncio.CancelledError)  # the probe was given up
    assert breaker.state() == "open"
    succeed(breaker)  # so the next one may look
    assert breaker.state() == "closed"


def test_only_one_of_many_threads_probes(breaker, clock):
    for _ in range(3):
        fail(breaker)
    clock.now += 10
    barrier, over = threading.Barrier(8, timeout=5), threading.Event()
    inside, turned_away = [], []

    def call():
        barrier.wait()
        try:
            with breaker.guard():
                inside.append(1)
                assert over.wait(5)
        except CoolingDown as refusal:
            turned_away.append(refusal.retry_after)
            if len(turned_away) == 7:
                over.set()

    threads = [threading.Thread(target=call, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert inside == [1] and turned_away == [0.0] * 7
    assert breaker.state() == "closed"


def test_calls_from_before_the_trouble_do_not_decide(breaker, clock):
    slow, slower = breaker.guard(), breaker.guard()
    slow.__enter__()
    slower.__enter__()
    for _ in range(3):
        fail(breaker)
    clock.now += 5
    slow.__exit__(None, None, None)
    assert breaker.state() == "open" and refused(breaker) == 5
    error = ConnectionError()
    assert not slower.__exit__(ConnectionError, error, None)
    assert refused(breaker) == 5  # the rest was not made longer either
    clock.now += 5
    with breaker.guard():
        assert breaker.state() == "probing"


def test_keys_are_apart(breaker):
    for _ in range(3):
        fail(breaker, "a")
        succeed(breaker, "b")
    assert (breaker.state("a"), breaker.state("b")) == ("open", "closed")
    refused(breaker, "a")
    succeed(breaker, "b")


def test_the_number_of_keys_is_limited_and_healthy_ones_are_not_kept(clock):
    breaker = Breaker(failures=1, rest=10, max_keys=3, clock=clock)
    for number in range(100):
        succeed(breaker, number)
    assert len(breaker._entries) == 0
    for key in "abc":
        fail(breaker, key)
    refused(breaker, "a")  # used again, so it is not the oldest any more
    fail(breaker, "d")
    assert [breaker.state(key) for key in "abcd"] == ["open", "closed", "open", "open"]
    assert len(breaker._entries) == 3


def test_a_probe_whose_key_was_forgotten_is_harmless(clock):
    breaker = Breaker(failures=1, rest=10, max_keys=1, clock=clock)
    fail(breaker, "a")
    clock.now += 10
    with breaker.guard("a"):
        fail(breaker, "b")
    assert (breaker.state("a"), breaker.state("b")) == ("closed", "open")


def test_it_guards_coroutines(breaker, clock):
    async def main():
        async def call(error=None):
            with breaker.guard("host"):
                await asyncio.sleep(0)
                if error:
                    raise error

        results = await asyncio.gather(
            *(call(TimeoutError()) for _ in range(3)), return_exceptions=True
        )
        assert [type(result) for result in results] == [TimeoutError] * 3
        with pytest.raises(CoolingDown):
            await call()
        clock.now += 10
        probe = asyncio.create_task(call())
        await asyncio.sleep(0)
        with pytest.raises(CoolingDown):
            await call()
        probe.cancel()
        with pytest.raises(asyncio.CancelledError):
            await probe
        await call()
        assert breaker.state("host") == "closed"

    asyncio.run(asyncio.wait_for(main(), 5))


@pytest.mark.parametrize("wrong", [{"failures": 0}, {"rest": 0}, {"max_keys": 0}])
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError):
        Breaker(**wrong)


def test_the_benchmark_waits_less():
    tasks = SUITE.datasets["small"]()
    always, breaker = (variant.run(tasks) for variant in SUITE.variants)
    assert SUITE.equivalent(always, breaker)
    assert breaker.waited < always.waited and breaker.sent < always.sent
