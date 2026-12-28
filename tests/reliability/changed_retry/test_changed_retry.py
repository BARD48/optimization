import asyncio
import math

import pytest

from velopt.reliability.changed_retry import retry_with_change, retry_with_change_async


class Work:
    """Gives a result, or raises an error, for each value of ``mode``."""

    def __init__(self, **outcomes):
        self.outcomes, self.calls = outcomes, []

    def __call__(self, mode, size):
        self.calls.append((mode, size))
        outcome = self.outcomes[mode]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def sync(work, **options):
    return retry_with_change(
        work, {"mode": "a", "size": 7}, change={"mode": "b"}, signals=len, **options
    )


def through_async(work, **options):
    async def run(**settings):
        await asyncio.sleep(0)
        return work(**settings)

    return asyncio.run(
        retry_with_change_async(
            run, {"mode": "a", "size": 7}, change={"mode": "b"}, signals=len, **options
        )
    )


both = pytest.mark.parametrize("retry", [sync, through_async])


@both
def test_a_good_result_is_not_tried_again(retry):
    work = Work(a="")
    kept = retry(work)
    assert (kept.value, kept.signals, kept.changed, kept.runs) == ("", 0, False, 1)
    assert work.calls == [("a", 7)] and kept.other_signals is None
    assert retry(Work(a="xx"), acceptable=2).runs == 1


@both
@pytest.mark.parametrize(
    ("first", "second", "value", "changed"),
    [
        ("xxx", "", "", True),
        ("xxx", "yy", "yy", True),
        ("xxx", "yyy", "xxx", False),  # a tie
        ("xxx", "yyyy", "xxx", False),
        ("xxx", OSError("b"), "xxx", False),
        (OSError("a"), "yyyyyy", "yyyyyy", True),
    ],
)
def test_the_one_with_fewer_signals_is_kept(retry, first, second, value, changed):
    work = Work(a=first, b=second)
    kept = retry(work)
    assert (kept.value, kept.changed, kept.runs) == (value, changed, 2)
    assert work.calls == [("a", 7), ("b", 7)]  # one more run, and one setting different
    other = first if changed else second
    assert kept.other_signals == (math.inf if isinstance(other, OSError) else len(other))
    assert kept.signals == len(value)


@both
def test_if_both_fail_the_first_error_is_raised(retry):
    work = Work(a=OSError("first"), b=KeyError("second"))
    with pytest.raises(OSError, match="first") as caught:
        retry(work)
    assert len(work.calls) == 2
    assert caught.value.__notes__ == [
        "a second run with {'mode': 'b'} failed too: KeyError('second')"
    ]


@both
def test_errors_of_the_counting_are_not_failures_of_the_work(retry):
    work = Work(a=5)  # has no length
    with pytest.raises(TypeError):
        retry(work)
    assert len(work.calls) == 1


@pytest.mark.parametrize("wrong", [math.nan, -1])
def test_signals_must_be_a_number(wrong):
    with pytest.raises(ValueError, match="signals"):
        retry_with_change(
            Work(a=1), {"mode": "a", "size": 1}, change={"size": 2}, signals=lambda _: wrong
        )


@both
def test_an_interruption_is_passed_on_at_once(retry):
    work = Work(a=KeyboardInterrupt(), b="")
    with pytest.raises(KeyboardInterrupt):
        retry(work)
    assert len(work.calls) == 1


def test_a_cancellation_is_no_failure():
    async def main():
        calls = []

        async def run(mode):
            calls.append(mode)
            await asyncio.Event().wait()

        task = asyncio.create_task(
            retry_with_change_async(run, {"mode": "a"}, change={"mode": "b"}, signals=len)
        )
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.wait([task])
        assert task.cancelled() and calls == ["a"]

    asyncio.run(asyncio.wait_for(main(), 5))


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({}, "exactly one"),
        ({"mode": "b", "size": 8}, "exactly one"),
        ({"colour": 1}, "not one of the settings"),
        ({"mode": "a"}, "already"),
    ],
)
def test_the_change_is_checked_before_anything_runs(change, reason):
    work, settings = Work(a=""), {"mode": "a", "size": 7}
    with pytest.raises(ValueError, match=reason):
        retry_with_change(work, settings, change=change, signals=len)
    with pytest.raises(ValueError, match=reason):
        asyncio.run(retry_with_change_async(work, settings, change=change, signals=len))
    assert not work.calls and settings == {"mode": "a", "size": 7}
