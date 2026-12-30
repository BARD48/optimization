import asyncio
import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.concurrency.in_flight_per_key import PerKeyLimit, TooManyInFlight
from velopt.concurrency.in_flight_per_key.baseline import NoKeyLimit

LIMIT = 5


def run(main):
    return asyncio.run(asyncio.wait_for(main, LIMIT))


def test_one_more_than_allowed_is_refused_at_once_with_a_hint():
    limit = PerKeyLimit(2, retry_after=7.5)
    with limit.admit("anna"), limit.admit("anna"):
        with pytest.raises(TooManyInFlight, match=r"'anna' has 2 .* retry in 7\.5 s") as refusal:
            limit.admit("anna").__enter__()
        assert (refusal.value.key, refusal.value.limit, refusal.value.retry_after) == (
            "anna",
            2,
            7.5,
        )
        assert limit.in_flight("anna") == 2  # the refused one does not count
        with limit.admit("ben"):  # others are not concerned
            assert len(limit) == 2
    assert len(limit) == 0
    with limit.admit("anna"):
        assert limit.in_flight("anna") == 1


def test_requests_that_wait_for_the_global_limit_count_too():
    async def main():
        limit, slots, refused = PerKeyLimit(3), asyncio.Semaphore(1), 0
        release = asyncio.Event()

        async def request(key):
            nonlocal refused
            try:
                with limit.admit(key):
                    async with slots:
                        await release.wait()
            except TooManyInFlight:
                refused += 1

        greedy = [asyncio.create_task(request("greedy")) for _ in range(10)]
        await asyncio.sleep(0)
        quiet = asyncio.create_task(request("quiet"))
        await asyncio.sleep(0)
        assert (refused, limit.in_flight("greedy"), limit.in_flight("quiet")) == (7, 3, 1)
        release.set()
        await asyncio.gather(*greedy, quiet)
        assert (refused, len(limit)) == (7, 0)

    run(main())


@pytest.mark.parametrize("error", [LookupError, KeyboardInterrupt, GeneratorExit])
def test_an_error_gives_the_place_back(error):
    limit = PerKeyLimit(1)
    for _ in range(3):
        with pytest.raises(error), limit.admit("key"):
            raise error
    assert len(limit) == 0


def test_a_cancelled_request_gives_its_place_back_waiting_or_running():
    async def main():
        limit, slots = PerKeyLimit(4), asyncio.Semaphore(2)

        async def request():
            with limit.admit("key"):
                async with slots:
                    await asyncio.Event().wait()

        tasks = [asyncio.create_task(request()) for _ in range(4)]
        await asyncio.sleep(0)
        assert limit.in_flight("key") == 4
        for left, task in zip((3, 2, 1, 0), reversed(tasks), strict=True):
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert limit.in_flight("key") == left
        assert len(limit) == 0

    run(main())


def test_threads_never_exceed_the_limit_and_the_table_ends_empty():
    limit, lock = PerKeyLimit(3), threading.Lock()
    inside, most, admitted, refused = dict.fromkeys(range(4), 0), 0, 0, 0

    def job(seed):
        nonlocal most, admitted, refused
        pick = random.Random(seed)
        for _ in range(500):
            key = pick.randrange(4)
            try:
                with limit.admit(key):
                    with lock:
                        inside[key] += 1
                        admitted += 1
                        most = max(most, inside[key])
                    with lock:
                        inside[key] -= 1
            except TooManyInFlight:
                with lock:
                    refused += 1

    together = threading.Barrier(5)

    def crowd(_):
        try:
            with limit.admit("crowd"):
                together.wait(LIMIT)
                together.wait(LIMIT)
                return True
        except TooManyInFlight:
            together.wait(LIMIT)
            together.wait(LIMIT)
            return False

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(job, range(8)))
        assert sorted(pool.map(crowd, range(5))) == [False, False, True, True, True]
    assert admitted + refused == 8 * 500
    assert most <= 3
    assert len(limit) == 0


def test_the_table_does_not_grow_with_the_keys_it_has_seen():
    limit = PerKeyLimit(1)
    for number in range(5000):
        with limit.admit(number):
            assert len(limit) == 1
    assert len(limit) == 0


def test_a_client_that_keeps_to_its_limit_sees_no_difference():
    async def main():
        async def serve(limit, slots, number):
            with limit.admit(number % 10):
                async with slots:
                    await asyncio.sleep(0)
                    return number

        results = []
        for limit in (NoKeyLimit(), PerKeyLimit(5)):
            slots = asyncio.Semaphore(3)
            results.append(await asyncio.gather(*(serve(limit, slots, n) for n in range(50))))
        assert results[0] == results[1]

    run(main())


@pytest.mark.parametrize(("per_key", "retry_after"), [(0, 1), (1, -1)])
def test_wrong_settings_are_refused(per_key, retry_after):
    with pytest.raises(ValueError, match="must"):
        PerKeyLimit(per_key, retry_after=retry_after)
