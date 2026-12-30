import asyncio
import random
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.measurement.purpose_ledger import PurposeLedger, PurposeTotals
from velopt.measurement.purpose_ledger.baseline import CallTotals
from velopt.measurement.purpose_ledger.benchmark import SUITE


class Clock:
    def __init__(self):
        self.now = 50.0

    def __call__(self):
        return self.now


def book(ledger, sent=1, received=0):
    with ledger.call(sent) as call:
        call.received(received)


def test_calls_are_booked_under_their_purpose():
    ledger = PurposeLedger()
    with ledger.purpose("answer"):
        book(ledger, 10, 5)
        with ledger.purpose("rank"):
            book(ledger, 100)
            book(ledger, 200)
        book(ledger, 1)
    book(ledger, 7)
    totals = ledger.totals()
    assert {name: (entry.calls, entry.sent) for name, entry in totals.items()} == {
        "answer > rank": (2, 300),
        "answer": (2, 11),
        "(unnamed)": (1, 7),
    }
    assert list(totals) == ["answer > rank", "answer", "(unnamed)"]  # the largest first
    assert ledger.total().calls == 5 and ledger.total().sent == 318


def test_times_retries_and_sizes():
    clock = Clock()
    ledger = PurposeLedger(clock=clock)
    with ledger.call(sent=100) as call:
        clock.now += 2
        call.retry()
        call.received(0)  # an empty piece is no output
        clock.now += 3
        call.received(10)
        clock.now += 4
        call.received(20)
    assert ledger.total() == PurposeTotals(
        calls=1,
        failed=0,
        retries=1,
        sent=200,
        received=30,
        seconds=9,
        answered=1,
        first_output_seconds=5,
    )
    with ledger.call():
        clock.now += 1
    assert ledger.total().mean_first_output == 5  # the silent call does not count
    assert PurposeLedger().total().mean_first_output is None


def test_a_failed_call_is_booked_and_its_error_goes_on():
    ledger = PurposeLedger()
    with pytest.raises(ConnectionError), ledger.purpose("answer"), ledger.call(5) as call:
        call.received(3)
        raise ConnectionError("gone")
    entry = ledger.totals()["answer"]
    assert (entry.calls, entry.failed, entry.sent, entry.received) == (1, 1, 5, 3)
    book(ledger)
    assert "(unnamed)" in ledger.totals()  # the purpose ended with its block


def test_a_cancelled_call_is_booked():
    async def run():
        ledger, started = PurposeLedger(), asyncio.Event()

        async def ask():
            with ledger.call(5):
                started.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(ask())
        await started.wait()
        assert ledger.total().calls == 0  # not over yet
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert ledger.total().failed == 1

    asyncio.run(asyncio.wait_for(run(), 10))


def test_the_number_of_purposes_is_limited():
    ledger = PurposeLedger(max_purposes=3)
    for number in range(50):
        with ledger.purpose(f"p{number}"):
            book(ledger, 1)
    with ledger.purpose("p1"):
        book(ledger, 1)
    totals = ledger.totals()
    assert {name: entry.calls for name, entry in totals.items()} == {
        "(other)": 47,
        "p0": 1,
        "p1": 2,
        "p2": 1,
    }
    assert ledger.total().calls == 51


def test_recursion_and_long_names_do_not_grow():
    ledger = PurposeLedger()

    def deep(level):
        with ledger.purpose("walk" * 100):
            book(ledger)
            if level:
                deep(level - 1)

    deep(20)
    (name,) = ledger.totals()
    assert len(name) == 80 and ledger.total().calls == 21


def test_tasks_do_not_mix_their_purposes():
    async def run():
        ledger, pick = PurposeLedger(), random.Random(4)

        async def ask(size):
            with ledger.call(size) as call:
                await asyncio.sleep(0)
                call.received(1)

        async def step(name, size):
            with ledger.purpose(name):
                for _ in range(pick.randrange(4)):
                    await asyncio.sleep(0)
                await asyncio.gather(*(ask(size) for _ in range(3)))
                await asyncio.to_thread(book, ledger, size)

        await asyncio.gather(*(step(f"p{n % 5}", n % 5 + 1) for n in range(50)))
        for number in range(5):
            entry = ledger.totals()[f"p{number}"]
            assert (entry.calls, entry.sent) == (40, 40 * (number + 1))
        return ledger

    ledger = asyncio.run(asyncio.wait_for(run(), 30))
    assert ledger.total() == sum(ledger.totals().values(), PurposeTotals())


def test_threads_lose_nothing():
    ledger = PurposeLedger(max_purposes=4)

    def work(number):
        for n in range(200):
            with ledger.purpose(f"p{(number + n) % 6}"):
                book(ledger, 2, 3)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(work, range(8)))
    total = ledger.total()
    assert (total.calls, total.sent, total.received) == (1600, 3200, 4800)
    assert len(ledger.totals()) == 5


def test_two_ledgers_are_independent():
    one, two = PurposeLedger(), PurposeLedger()
    with one.purpose("a"):
        book(two)
    assert list(two.totals()) == ["(unnamed)"] and one.totals() == {}


def test_a_ledger_needs_room():
    with pytest.raises(ValueError, match="max_purposes"):
        PurposeLedger(max_purposes=0)


def test_the_usual_totals_are_the_same_without_the_reasons():
    totals = CallTotals()
    with pytest.raises(KeyError), totals.call(5) as outputs:
        outputs.append(2)
        raise KeyError("x")
    assert (totals.calls, totals.sent, totals.received) == (1, 5, 2)
    calls = SUITE.datasets["small"]()
    plain, ledger = (variant.run(calls) for variant in SUITE.variants)
    assert SUITE.equivalent(plain, ledger)
    assert ledger.largest == "rank" and ledger.explained == ledger.sent + ledger.received
