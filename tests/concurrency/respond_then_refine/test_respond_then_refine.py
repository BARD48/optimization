import asyncio
import logging
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.respond_then_refine import NewestShown, Refined, baseline, refining


def run(main):
    return run_virtual(main, strict=True)


def after(seconds, value=None, error=None):
    async def extra():
        await asyncio.sleep(seconds)
        if error:
            raise error
        return value

    return extra


async def collect(results):
    """Each result with the second at which it came."""
    loop = asyncio.get_running_loop()
    began, seen = loop.time(), []
    async with aclosing(results):
        async for result in results:
            seen.append((round(loop.time() - began, 3), result.value, result.final))
    return seen


def test_all_extras_in_time_give_one_final_answer():
    async def main():
        extras = {"a": after(0.1, 1), "b": after(0.2, 2)}
        assert await collect(refining(dict, extras, patience=1)) == [(0.2, {"a": 1, "b": 2}, True)]

    run(main())


def test_an_answer_after_the_patience_and_a_better_one_once():
    async def main():
        extras = {"quick": after(0.1, 1), "slow": after(3, 2), "slower": after(5, 3)}
        assert await collect(refining(dict, extras, patience=0.5)) == [
            (0.5, {"quick": 1}, False),
            (5, {"quick": 1, "slow": 2, "slower": 3}, True),
        ]

    run(main())


def test_no_second_result_without_a_difference():
    async def main():
        def build(found):
            return sorted(name for name, value in found.items() if value)

        extras = {"slow": after(3, 0)}
        assert await collect(refining(build, extras, patience=0.5)) == [(0.5, [], False)]
        shouting = refining(
            lambda found: "A" if found else "a",
            extras,
            patience=0.5,
            same=lambda one, other: one.lower() == other.lower(),
        )
        assert await collect(shouting) == [(0.5, "a", False)]

    run(main())


def test_no_extras_and_no_patience():
    async def main():
        assert await collect(refining(dict, {}, patience=0)) == [(0, {}, True)]
        assert await collect(refining(dict, {"a": after(1, 1)}, patience=0)) == [
            (0, {}, False),
            (1, {"a": 1}, True),
        ]

    run(main())


def test_failures_are_reported_and_not_seen():
    async def main():
        told = []
        extras = {
            "early": after(0.1, error=OSError("one")),
            "late": after(2, error=OSError("two")),
            "endless": after(1000, 1),
            "good": after(1, "yes"),
        }
        results = refining(
            dict,
            extras,
            patience=0.5,
            limit=10,
            on_error=lambda name, error: told.append((name, type(error))),
        )
        assert await collect(results) == [(0.5, {}, False), (10, {"good": "yes"}, True)]
        assert told == [("early", OSError), ("late", OSError), ("endless", TimeoutError)]

    run(main())


def test_failures_are_logged_by_default(caplog):
    with caplog.at_level(logging.WARNING):
        seen = run(collect(refining(dict, {"map": after(0, error=OSError("x"))}, patience=1)))
    assert seen == [(0, {}, True)]
    assert "without map" in caplog.text


def test_errors_of_the_build():
    async def main():
        told = []

        def broken(found):
            raise ZeroDivisionError

        with pytest.raises(ZeroDivisionError):
            await collect(refining(broken, {"a": after(9, 1)}, patience=1))

        def broken_later(found):
            return 1 / (1 - len(found))

        results = refining(
            broken_later, {"a": after(9, 1)}, patience=1, on_error=lambda *what: told.append(what)
        )
        assert await collect(results) == [(1, 1, False)]
        assert told[0][0] == "build" and isinstance(told[0][1], ZeroDivisionError)

    run(main())


@pytest.mark.parametrize("moment", ["before the answer", "after the answer"])
@pytest.mark.parametrize("how", ["closed", "cancelled"])
def test_a_consumer_that_leaves_ends_the_extras(moment, how):
    async def main():
        ended = []

        async def extra():
            try:
                await asyncio.sleep(100)
            finally:
                await asyncio.sleep(0.5)  # a cleanup that takes a moment
                ended.append(True)

        async def consume():
            results = refining(dict, {"a": extra, "b": extra}, patience=1)
            async with aclosing(results):
                async for _ in results:
                    if how == "closed":
                        break

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.2 if moment == "before the answer" else 2)
        task.cancel()
        await asyncio.wait([task])
        assert ended == [True, True]
        assert asyncio.all_tasks() == {asyncio.current_task()}

    run(main())


def test_an_older_result_never_replaces_a_newer_one():
    async def main():
        place = NewestShown()

        async def request(started, name, slow):
            await asyncio.sleep(started)
            history = []
            results = refining(
                lambda found: (name, *found.values()), {"x": after(slow, "more")}, patience=0.1
            )
            async with aclosing(results):
                async for result in results:
                    history.append(place.offer(result))
            return history

        old, new = await asyncio.gather(request(0, "old", 5), request(1, "new", 2))
        assert old == [True, False]  # its better version came after the newer request's answer
        assert new == [True, True]
        assert place.shown.value == ("new", "more")
        assert not place.offer(place.shown)

    run(main())


def test_revisions_can_be_numbered_by_the_caller():
    async def main():
        results = refining(dict, {"a": after(1, 1)}, patience=0, request=41)
        async with aclosing(results):
            assert [result.revision async for result in results] == [(41, 0), (41, 1)]

    run(main())
    place = NewestShown()
    order = [(2, 0), (1, 1), (2, 1), (2, 0), (3, 0), (2, 1)]
    taken = [place.offer(Refined(None, revision, False)) for revision in order]
    assert taken == [True, False, True, False, True, False]


def test_the_last_version_equals_the_answer_that_waits_for_all():
    async def main():
        pick = random.Random(7)
        for _ in range(60):
            extras = {
                str(number): after(
                    pick.choice([0, 0.1, 0.5, 3]),
                    pick.choice([None, number]),
                    pick.choice([None, None, OSError()]),
                )
                for number in range(pick.randrange(5))
            }
            expected = await collect(baseline.complete(dict, extras))
            seen = await collect(
                refining(dict, extras, patience=pick.choice([0, 0.1, 1]), on_error=lambda *_: None)
            )
            assert 1 <= len(seen) <= 2 and seen[-1][1] == expected[0][1]
            assert seen[-1][0] <= expected[0][0] or not seen[0][2]

    run(main())


@pytest.mark.parametrize("wrong", [{"patience": -1}, {"patience": 5, "limit": 4}])
def test_wrong_arguments(wrong):
    with pytest.raises(ValueError, match="patience"):
        run(collect(refining(dict, {}, **wrong)))
