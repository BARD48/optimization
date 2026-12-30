import asyncio

import pytest

from velopt.concurrency.bundled_followup import baseline, with_checks


def run(body):
    async def main():
        await asyncio.wait_for(body(), 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())


async def step():
    return ["ab", "abc"]


async def odd(items):
    return [item for item in items if len(item) % 2]


def same(items):
    return items


def test_one_trip_finds_what_separate_trips_find():
    async def body():
        trips = []

        async def send(there):
            trips.append(1)
            return await there()

        usual = await baseline.step_then_checks(send, step, {"odd": odd}, changed=same)
        bundled = await with_checks(step, {"odd": odd}, changed=same)
        assert bundled.result == usual.result == ["ab", "abc"]
        assert bundled.findings == usual.findings == {"odd": ["abc"]}
        assert len(trips) == 2 and not bundled.unchecked

    run(body)


def test_only_changed_outputs_are_checked_and_none_means_no_check():
    async def body():
        asked = []

        async def note(items):
            asked.append(items)
            return []

        await with_checks(step, {"n": note}, changed=lambda result: result[1:])
        nothing = await with_checks(step, {"n": note}, changed=lambda result: [])
        assert asked == [["abc"]]
        assert nothing.findings == {"n": ()}

    run(body)


def test_a_failing_or_slow_check_does_not_hide_the_result():
    async def body():
        ended = []

        async def broken(items):
            raise KeyError("x")

        async def endless(items):
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(True)

        answer = await with_checks(
            step, {"a": broken, "b": endless, "c": odd}, changed=same, timeout=0.01
        )
        assert answer.result == ["ab", "abc"]
        assert answer.findings == {"c": ["abc"]}
        assert answer.unchecked["a"].startswith("KeyError")
        assert answer.unchecked["b"] == "no answer in time"
        assert ended == [True]

    run(body)


def test_a_broken_change_reader_is_reported_and_a_broken_step_raised():
    async def body():
        def broken(result):
            raise ValueError("no")

        answer = await with_checks(step, {"odd": odd}, changed=broken)
        assert answer.result and answer.unchecked == {"odd": "ValueError: no"}
        ran = []

        async def fail():
            raise OSError

        async def check(items):
            ran.append(1)
            return []

        with pytest.raises(OSError):
            await with_checks(fail, {"c": check}, changed=same)
        assert not ran

    run(body)


def test_cancelling_the_call_cancels_the_checks():
    async def body():
        started, ended = asyncio.Event(), []

        async def endless(items):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.append(True)

        call = asyncio.create_task(with_checks(step, {"e": endless}, changed=same, timeout=None))
        await started.wait()
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
        assert ended == [True]

    run(body)


def test_a_time_limit_must_be_positive():
    async def body():
        for timeout in (0, -1, float("nan")):
            with pytest.raises(ValueError):
                await with_checks(step, {}, changed=same, timeout=timeout)

    run(body)
