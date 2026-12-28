import asyncio
import random

import pytest

from experiments.concurrency.gate_before_pool import GatedPool, baseline
from velopt.bench.virtual_time import run_virtual


def run(main):
    return run_virtual(main, strict=True)


def connections(count):
    free = asyncio.Queue()
    for number in range(count):
        free.put_nowait(number)
    return free


@pytest.mark.parametrize("seed", range(4))
def test_the_wait_moves_and_does_not_shrink(seed):
    async def main():
        pick = random.Random(seed)
        jobs = [pick.uniform(0.1, 2) for _ in range(100)]
        clock, runs = asyncio.get_running_loop().time, []
        for gated in (False, True):
            free, order, started = connections(3), [], clock()
            if gated:
                pool = GatedPool(free.get, free.put_nowait, places=3, clock=clock)
            else:
                pool = baseline.PlainPool(free.get, free.put_nowait, clock=clock)

            async def job(number, seconds, pool=pool, order=order):
                async with pool.lease():
                    order.append(number)
                    await asyncio.sleep(seconds)

            await asyncio.gather(*(job(n, seconds) for n, seconds in enumerate(jobs)))
            assert free.qsize() == 3
            runs.append((order, pool.waits, clock() - started))
        (order, plain, seconds), (gated_order, gated, gated_seconds) = runs
        assert gated_order == order == list(range(100))
        assert gated.total == pytest.approx(plain.total) and gated_seconds == pytest.approx(seconds)
        assert plain.gate == 0 and gated.pool == pytest.approx(0) and gated.gate > 0

    run(main())


def test_errors_and_cancellations_give_everything_back():
    async def main():
        free = connections(1)
        clock = asyncio.get_running_loop().time
        pool = GatedPool(free.get, free.put_nowait, places=1, clock=clock)

        async def job():
            async with pool.lease():
                await asyncio.sleep(10)

        with pytest.raises(LookupError):
            async with pool.lease():
                raise LookupError
        holding, waiting = asyncio.create_task(job()), asyncio.create_task(job())
        await asyncio.sleep(1)
        waiting.cancel()  # at the gate
        holding.cancel()  # with the connection
        await asyncio.wait({holding, waiting})
        taken = free.get_nowait()
        blocked = asyncio.create_task(job())
        await asyncio.sleep(1)
        blocked.cancel()  # past the gate, in the pool
        await asyncio.wait({blocked})
        free.put_nowait(taken)
        async with pool.lease() as connection:
            assert connection == 0
        assert free.qsize() == 1

    run(main())


def test_wrong_places():
    with pytest.raises(ValueError, match="places"):
        GatedPool(print, print, places=0)
