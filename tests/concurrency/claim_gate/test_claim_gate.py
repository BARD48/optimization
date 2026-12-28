import asyncio
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.claim_gate import BacklogGate, baseline


def run(main):
    return run_virtual(main, strict=True)


async def passes(gate, within=0.5):
    """Whether a claimer is let through at once."""
    try:
        async with asyncio.timeout(within):
            await gate.ready()
    except TimeoutError:
        return False
    return True


def test_it_closes_at_the_high_mark_and_opens_at_the_low_one():
    async def main():
        backlog = 0
        gate = BacklogGate(lambda: backlog, high=5, low=2)
        seen = {}
        for step, now in enumerate((0, 4, 5, 9, 4, 3, 2, 3, 4, 5, 3, 0)):
            backlog = now
            seen[step] = await passes(gate)
            assert gate.open == seen[step]
        assert [step for step, passed in seen.items() if passed] == [0, 1, 6, 7, 8, 11]

    run(main())


def test_the_low_mark_is_half_of_the_high_one_if_not_given():
    async def main():
        backlog = 10
        gate = BacklogGate(lambda: backlog, high=10)
        assert not await passes(gate)
        backlog = 6
        assert not await passes(gate)
        backlog = 5
        assert await passes(gate)

    run(main())


def test_nothing_is_claimed_while_it_is_closed_and_then_at_once():
    async def main():
        loop, backlog = asyncio.get_running_loop(), 5
        gate = BacklogGate(lambda: backlog, high=5, low=1, check_every=100)
        claimer = asyncio.create_task(gate.ready())
        await asyncio.sleep(3)
        for now in (4, 3, 2):
            backlog = now
            gate.changed()
            await asyncio.sleep(1)
            assert not claimer.done()
        backlog, before = 1, loop.time()
        gate.changed()
        await claimer
        assert loop.time() == before

    run(main())


def test_without_a_hint_it_is_noticed_at_the_next_look():
    async def main():
        loop, looks, started = asyncio.get_running_loop(), 0, asyncio.get_running_loop().time()

        def backlog():
            nonlocal looks
            looks += 1
            return 9 if loop.time() < started + 100.5 else 0

        gate = BacklogGate(backlog, high=5, check_every=2)
        await asyncio.gather(*(gate.ready() for _ in range(50)))
        assert loop.time() - started == pytest.approx(102)
        assert looks == 51 + 50  # one looks for all while it is closed, then each once

    run(main())


@pytest.mark.parametrize("claimers", [1, 3, 10])
def test_several_claimers_exceed_the_mark_by_less_than_their_number(claimers):
    async def main():
        pick, waiting, jobs = random.Random(claimers), [], iter(range(300))
        gate, peak, done = BacklogGate(lambda: len(waiting), high=6, low=3), 0, []

        async def claimer():
            nonlocal peak
            while True:
                await gate.ready()
                assert len(waiting) < 6
                job = next(jobs, None)
                if job is None:
                    return
                await asyncio.sleep(pick.random())
                waiting.append(job)
                peak = max(peak, len(waiting))

        async def stage():
            while len(done) < 300:
                if waiting:
                    done.append(waiting.pop(0))
                    if pick.random() < 0.7:
                        gate.changed()
                await asyncio.sleep(pick.random())

        await asyncio.gather(stage(), *(claimer() for _ in range(claimers)))
        assert sorted(done) == list(range(300))
        assert 6 <= peak <= 6 + claimers - 1

    run(main())


def test_an_unknown_backlog_counts_as_full_for_that_look_only():
    async def main():
        answers = iter([3, None, OSError("away"), 4, 3])

        def backlog():
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        gate = BacklogGate(backlog, high=5, low=1, check_every=1)
        assert await passes(gate)
        assert not await passes(gate)
        assert gate.error is None
        assert not await passes(gate)
        assert str(gate.error) == "away"
        assert await passes(gate)  # between the marks, and it was open before

    run(main())


def test_the_backlog_may_have_to_be_fetched():
    async def main():
        backlog = 7

        async def fetch():
            await asyncio.sleep(0.1)
            return backlog

        gate = BacklogGate(fetch, high=5, low=1, check_every=1)
        claimer = asyncio.create_task(gate.ready())
        await asyncio.sleep(0.05)
        backlog = 0
        gate.changed()  # says something about the time after the look that is under way
        await asyncio.sleep(0.2)
        assert claimer.done()

    run(main())


def test_a_hint_during_a_look_is_not_lost():
    async def main():
        loop, answers = asyncio.get_running_loop(), iter([9, 0])

        async def fetch():
            answer = next(answers)
            await asyncio.sleep(0.1)
            return answer

        gate, began = BacklogGate(fetch, high=5, check_every=1000), loop.time()
        claimer = asyncio.create_task(gate.ready())
        await asyncio.sleep(0.05)
        gate.changed()
        await claimer
        assert loop.time() - began == pytest.approx(0.2)

    run(main())


def test_claimers_pass_in_order_and_cancelled_ones_leave():
    async def main():
        backlog, passed = 9, []
        gate = BacklogGate(lambda: backlog, high=5)

        async def claimer(number):
            await gate.ready()
            passed.append(number)

        tasks = [asyncio.create_task(claimer(number)) for number in range(8)]
        await asyncio.sleep(5)
        for number in (0, 3, 7):  # the one that looks, one in the middle, the last
            tasks[number].cancel()
        await asyncio.sleep(0)
        backlog = 0
        gate.changed()
        await asyncio.gather(*tasks, return_exceptions=True)
        assert passed == [1, 2, 4, 5, 6]

    run(main())


def test_the_usual_way_is_always_open():
    async def main():
        gate = baseline.AlwaysOpen()
        gate.changed()
        assert await passes(gate) and gate.open

    run(main())


@pytest.mark.parametrize(
    "arguments",
    [{"high": 0}, {"high": 5, "low": 5}, {"high": 5, "low": -1}, {"high": 5, "check_every": 0}],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must"):
        BacklogGate(lambda: 0, **arguments)
