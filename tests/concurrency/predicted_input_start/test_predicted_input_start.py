import asyncio

import pytest

from velopt.concurrency.predicted_input_start import PredictedStart, baseline, digest_of


class Work:
    """Returns the input in capitals. ``gate`` holds it back; it records what was cancelled."""

    def __init__(self):
        self.gate = asyncio.Event()
        self.gate.set()
        self.seen = []
        self.cancelled = []
        self.fail = 0

    async def __call__(self, text):
        self.seen.append(text)
        try:
            await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled.append(text)
            raise
        if self.fail:
            self.fail -= 1
            raise OSError("broke")
        return text.upper()


def run(body):
    async def main():
        await asyncio.wait_for(body(), 5)
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(main())


def test_the_same_final_input_uses_the_early_run():
    async def body():
        work = Work()
        starter = PredictedStart(work)
        assert starter.propose("abc")
        assert starter.propose("abc")
        result = await starter.confirm("abc")
        assert (result.value, result.speculated) == ("ABC", True)
        assert work.seen == ["abc"]
        assert (starter.counts.started, starter.counts.used) == (1, 1)
        usual = await baseline.WaitThenStart(Work()).confirm("abc")
        assert usual.value == result.value

    run(body)


def test_a_different_final_input_cancels_and_runs_again():
    async def body():
        work = Work()
        work.gate.clear()
        starter = PredictedStart(work)
        starter.propose("abc")
        await asyncio.sleep(0)
        asyncio.get_running_loop().call_soon(work.gate.set)
        result = await starter.confirm("abcd")
        await starter.discard()
        assert (result.value, result.speculated) == ("ABCD", False)
        assert work.cancelled == ["abc"]
        assert starter.counts.discarded == 1

    run(body)


def test_a_new_proposal_replaces_the_old_one():
    async def body():
        work = Work()
        work.gate.clear()
        starter = PredictedStart(work)
        starter.propose("a")
        await asyncio.sleep(0)
        starter.propose("ab")
        work.gate.set()
        assert (await starter.confirm("ab")).speculated
        await starter.discard()
        assert work.cancelled == ["a"]

    run(body)


def test_too_many_bad_guesses_pause_it_until_the_guesses_are_good():
    async def body():
        work = Work()
        starter = PredictedStart(work, window=4, max_discard_share=0.5)
        for turn in range(4):
            starter.propose(f"x{turn}")
            await starter.confirm(f"y{turn}")
        assert starter.paused and not starter.propose("z")
        assert starter.counts.skipped == 1
        await starter.confirm("z")
        for turn in range(3):
            starter.propose(f"k{turn}")
            await starter.confirm(f"k{turn}")
        assert not starter.paused and starter.propose("again")
        await starter.discard()

    run(body)


def test_a_failed_early_run_is_repeated_and_a_second_failure_is_raised():
    async def body():
        work = Work()
        work.fail = 1
        starter = PredictedStart(work)
        starter.propose("a")
        result = await starter.confirm("a")
        assert (result.value, result.speculated, work.seen) == ("A", False, ["a", "a"])
        work.fail = 2
        starter.propose("b")
        with pytest.raises(OSError):
            await starter.confirm("b")

    run(body)


@pytest.mark.parametrize("final", ["abc", "other"])
def test_cancelling_confirm_cancels_the_work(final):
    async def body():
        work = Work()
        work.gate.clear()
        starter = PredictedStart(work)
        starter.propose("abc")
        await asyncio.sleep(0)
        waiting = asyncio.create_task(starter.confirm(final))
        for _ in range(3):
            await asyncio.sleep(0)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        await starter.discard()
        assert work.cancelled[-1] == final

    run(body)


def test_digest_and_arguments():
    assert digest_of("a") != digest_of(b"a")
    assert digest_of(bytearray(b"a")) == digest_of(b"a")
    with pytest.raises(TypeError):
        digest_of(1)
    for options in ({"window": 0}, {"max_discard_share": 1.5}):
        with pytest.raises(ValueError):
            PredictedStart(Work, **options)
