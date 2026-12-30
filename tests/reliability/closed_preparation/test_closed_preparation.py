import asyncio
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.reliability.closed_preparation import (
    PreparationOverrun,
    PreparationReport,
    close_preparation,
)

MARKS = {"opening": "<p>", "closing": "</p>"}


def run(main):
    return run_virtual(main, strict=True)


class Producer:
    """``first`` and ``second`` are chunks; one second each. Counts what it produces."""

    def __init__(self, first, second=("done",)):
        self.scripts = {"first": first, "second": second}
        self.log, self.units, self.partials, self.open = [], 0, [], 0

    async def stream(self, name):
        self.log.append(name)
        self.open += 1
        assert self.open == 1, "the first stream is closed before the second opens"
        try:
            for chunk in self.scripts["first" if name == "plan" else "second"]:
                await asyncio.sleep(1)
                if isinstance(chunk, Exception):
                    raise chunk
                self.units += 1
                yield chunk
        finally:
            self.open -= 1

    def start(self, prepare):
        return self.stream("plan" if prepare else "no plan")

    def resume(self, partial):
        self.partials.append(partial)
        return self.stream("resume")


async def read(producer, *, resume=True, **options):
    report, pieces, error = PreparationReport(), [], None
    items = close_preparation(
        producer.start,
        producer.resume if resume else None,
        **{**MARKS, **options},
        report=report,
        clock=asyncio.get_running_loop().time,
    )
    async with aclosing(items):
        try:
            async for piece in items:
                pieces.append(piece)
        except PreparationOverrun as caught:
            error = caught
    assert producer.open == 0
    return "".join(pieces), report, error


def cut_up(text, pick):
    pieces = []
    while text:
        size = pick.randint(1, 5)
        pieces.append(text[:size])
        text = text[size:]
    return pieces


def test_however_the_chunks_are_cut_only_the_visible_part_comes_out():
    pick = random.Random(1)
    text = " \n<p>think </ more </p</p>Answer <p> stays</p>."

    async def work():
        for _ in range(300):
            visible, report, _ = await read(Producer(cut_up(text, pick)))
            assert visible == "Answer <p> stays</p>." and report.cut is None

    run(work())


@pytest.mark.parametrize("text", ["plain answer", "<q>not ours</q>", "<p", "  ", ""])
def test_an_output_without_a_preparation_passes_through(text):
    producer = Producer(list(text))
    visible, report, error = run(read(producer, phase_size=2))
    assert (visible, error, report.cut) == (text, None, None)
    assert producer.log == ["plan"]


def test_a_long_preparation_is_closed_and_continued_once():
    producer = Producer(["<p>", "one ", "two ", "three ", "four "], ["ans", "wer"])
    visible, report, error = run(read(producer, phase_size=10, note="stop. "))
    assert (visible, error, report.cut) == ("answer", None, "size")
    assert producer.partials == ["<p>one two stop. </p>"]
    assert producer.log == ["plan", "resume"] and producer.units == 3 + 2
    assert [(call.kind, call.received) for call in report.calls] == [
        ("first", 11),
        ("continued", 6),
    ]


def test_the_closing_marker_is_added_exactly_once_wherever_the_cut_falls():
    whole = "<p>abcdefgh</p>visible"
    pick = random.Random(2)
    allowed = [whole[:n] for n in range(len("<p>abcdefgh") + 1)] + ["<p>"]

    async def work():
        for _ in range(400):
            producer = Producer(cut_up(whole, pick), ["visible"])
            visible, _, _ = await read(producer, phase_size=pick.randint(1, len(whole)))
            assert visible == "visible"
            for partial in producer.partials:
                assert partial.count("</p>") == 1 and partial.endswith("</p>")
                assert partial[:-4] in allowed

    run(work())


def test_a_marker_cut_in_the_middle_is_removed_before_closing():
    producer = Producer(["<p>idea", "</", "p>"], ["x"])
    run(read(producer, phase_size=8))
    assert producer.partials == ["<p>idea</p>"]


def test_a_chunk_that_completes_the_marker_is_never_cut():
    producer = Producer(["<p>idea</", "p>ok"])
    assert run(read(producer, phase_size=9))[0] == "ok"
    assert producer.log == ["plan"]


@pytest.mark.parametrize(
    "second",
    [["</p>ans"], ["\n</", "p>", "ans"], ["<p>again</p>", "ans"], ["</p><p>again</p>ans"]],
)
def test_nothing_of_a_preparation_in_the_continuation_is_shown(second):
    producer = Producer(["<p>", "long long long"], second)
    assert run(read(producer, phase_size=8))[0] == "ans"


def test_the_time_budget_of_the_phase():
    producer = Producer(["<p>"] + ["x"] * 100, ["ok"])
    visible, report, error = run(read(producer, phase_seconds=5.5, total_seconds=60))
    assert (visible, error, report.cut) == ("ok", None, "seconds")
    assert producer.units == 5 + 1


def test_after_the_preparation_only_the_total_counts():
    producer = Producer(["<p></p>"] + ["y"] * 30)
    visible, _, error = run(read(producer, phase_seconds=3, phase_size=20))
    assert visible == "y" * 30 and error is None


@pytest.mark.parametrize("budget", [{"total_seconds": 8.5}, {"total_size": 20}])
def test_the_total_covers_both_calls(budget):
    producer = Producer(["<p>"] + ["x"] * 100, ["y"] * 100)
    phase = {name.replace("total", "phase"): value / 2 for name, value in budget.items()}
    visible, report, error = run(read(producer, **phase, **budget))
    assert error.limit == next(iter(budget)).removeprefix("total_") and error.started
    assert report.received <= 21 and 0 < len(visible) < 100
    assert producer.log == ["plan", "resume"]


def test_a_producer_that_cannot_continue_starts_again_without_the_phase():
    producer = Producer(["<p>", "x" * 20], ["clean"])
    visible, report, _ = run(read(producer, resume=False, phase_size=10))
    assert visible == "clean" and producer.log == ["plan", "no plan"]
    assert report.calls[1].kind == "restarted"


def test_a_stream_that_ends_inside_is_continued_and_at_most_once():
    producer = Producer(["<p>half"], ["<p>again"])
    visible, report, error = run(read(producer))
    assert visible == "" and report.cut == "end" and (error.limit, error.started) == ("end", False)
    assert producer.log == ["plan", "resume"] and producer.partials == ["<p>half</p>"]


def test_a_producer_that_begins_inside():
    producer = Producer(["hm ", "hm </p>yes"])
    assert run(read(producer, opening=""))[0] == "yes"
    producer = Producer(["hm ", "hm ", "hm "], ["yes"])
    assert run(read(producer, opening="", phase_size=5))[0] == "yes"
    assert producer.partials == ["hm hm </p>"]


def test_usage_of_both_calls_is_added_up():
    producer = Producer(["<p>", {"input": 5}, "x" * 20], [{"input": 9}, "ok", {"output": 2}])
    _, report, _ = run(read(producer, phase_size=10))
    assert report.usage == {"input": 14, "output": 2}


@pytest.mark.parametrize("first", [["<p>", OSError("down")], ["<p></p>a", TimeoutError()]])
def test_errors_of_the_producer_are_raised_and_not_continued(first):
    producer = Producer(first)
    with pytest.raises((OSError, TimeoutError)):
        run(read(producer, phase_seconds=60, total_seconds=60))
    assert producer.log == ["plan"] and producer.open == 0


def test_cancellation_closes_the_stream():
    async def work():
        producer = Producer(["<p>"] + ["x"] * 50)
        task = asyncio.create_task(read(producer))
        await asyncio.sleep(3.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return producer.open, producer.log

    assert run(work()) == (0, ["plan"])


@pytest.mark.parametrize(
    "options",
    [{"closing": ""}, {"note": "a </p> b"}, {"phase_size": 0}, {"phase_size": 2, "total_size": 1}],
)
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        run(read(Producer([]), **options))
