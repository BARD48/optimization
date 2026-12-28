import asyncio

import pytest

from experiments.concurrency.hedged_request import baseline, hedged_request
from velopt.bench.virtual_time import run_virtual


def run(main):
    return run_virtual(main, strict=True)


class Service:
    """The n-th request takes ``plan[n][0]`` seconds and ends with ``plan[n][1]``."""

    def __init__(self, *plan):
        self.plan, self.sent, self.cancelled = plan, 0, 0

    async def __call__(self):
        seconds, result = self.plan[self.sent]
        self.sent += 1
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            await asyncio.sleep(0.01)
            self.cancelled += 1
            raise
        if isinstance(result, Exception):
            raise result
        return result


@pytest.mark.parametrize(
    ("plan", "result", "seconds", "sent"),
    [
        ([(1, "a")], "a", 1, 1),  # in time: no second request
        ([(9, "a"), (1, "b")], "b", 3.01, 2),  # the second one wins
        ([(4, "a"), (9, "b")], "a", 4.01, 2),  # the first one wins after all
        ([(3, OSError("a")), (5, "b")], "b", 7, 2),
        ([(9, "a"), (1, OSError("b"))], "a", 9, 2),
        ([(1, OSError("a"))], OSError, 1, 1),  # no retry
        ([(3, OSError("a")), (5, KeyError("b"))], OSError, 7, 2),
        ([(9, OSError("a")), (1, KeyError("b"))], OSError, 9, 2),
    ],
)
def test_who_wins_and_what_is_raised(plan, result, seconds, sent):
    async def main():
        service, now = Service(*plan), asyncio.get_running_loop().time
        started = now()
        if isinstance(result, str):
            assert await hedged_request(service, delay=2) == result
        else:
            with pytest.raises(result):
                await hedged_request(service, delay=2)
        assert now() - started == pytest.approx(seconds) and service.sent == sent
        assert service.cancelled == (seconds != int(seconds))

    run(main())


@pytest.mark.parametrize(("after", "running"), [(1, 1), (3, 2)])
def test_a_cancelled_caller_leaves_no_request(after, running):
    async def main():
        service = Service((99, "a"), (99, "b"))
        task = asyncio.create_task(hedged_request(service, delay=2))
        await asyncio.sleep(after)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert service.sent == service.cancelled == running

    run(main())


def test_a_stall_that_both_share_is_not_shortened():
    async def main():
        now = asyncio.get_running_loop().time
        over = now() + 50

        async def stalled():
            await asyncio.sleep(over - now())
            return "answer"

        for way in (baseline.one_request, hedged_request):
            over = now() + 50
            started = now()
            assert await way(stalled, delay=1) == "answer"
            assert now() - started == pytest.approx(50)

    run(main())


def test_wrong_delay():
    async def main():
        with pytest.raises(ValueError, match="delay"):
            await hedged_request(Service(), delay=-1)

    run(main())
