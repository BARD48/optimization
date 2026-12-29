import asyncio
import random
from contextlib import aclosing

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.final_delegation import (
    AnswerBroken,
    Delegation,
    Entry,
    NoAnswer,
    NothingFound,
    baseline,
    coordinate,
)


def run(main):
    return run_virtual(main, strict=True)


class Fakes:
    """Steps and a coordinator that count what they produce."""

    def __init__(self, decisions, **outputs):
        self.decisions, self.outputs = list(decisions), outputs
        self.units = self.opened = self.closed = self.asked = 0

    async def decide(self, history):
        self.asked += 1
        decision = self.decisions.pop(0)
        return self.stream(decision) if isinstance(decision, str) else decision

    async def stream(self, script):
        self.opened += 1
        try:
            for piece in script.split("|"):
                await asyncio.sleep(1)
                if piece == "!":
                    raise RuntimeError("broken")
                if piece == "?":
                    raise NothingFound("no such page")
                self.units += 1
                yield piece
        finally:
            self.closed += 1

    @property
    def steps(self):
        return {name: (lambda _, s=script: self.stream(s)) for name, script in self.outputs.items()}


def alone(step):
    return [Delegation(step, "q", answers_alone=True)]


async def read(fakes, loop=coordinate, **options):
    history, pieces, error = [Entry("user", "q")], [], None
    try:
        async for piece in loop(fakes.decide, fakes.steps, history, **options):
            pieces.append(piece)
    except (AnswerBroken, NoAnswer, RuntimeError) as caught:
        error = caught
    assert fakes.opened == fakes.closed
    return pieces, history, error


def test_passed_on_output_is_produced_once_and_recorded_as_the_answer():
    fakes = Fakes([alone("a")], a="x|y|z")
    pieces, history, error = run(read(fakes))
    assert pieces == ["x", "y", "z"] and error is None
    assert (fakes.units, fakes.asked) == (3, 1)
    assert history[1:] == [Entry("answer", "xyz", "a")]


def test_the_baseline_gives_the_same_answer_for_twice_the_units():
    fakes = Fakes([alone("a"), "x|y|z"], a="x|y|z")
    pieces, history, _ = run(read(fakes, baseline.coordinate_and_rewrite))
    assert "".join(pieces) == "xyz" and fakes.units == 6
    assert [entry.kind for entry in history] == ["user", "result", "answer"]


def test_first_piece_arrives_while_the_step_is_still_working():
    async def work():
        fakes = Fakes([alone("a")], a="x|y|z")
        loop = asyncio.get_running_loop()
        began = loop.time()
        async with aclosing(coordinate(fakes.decide, fakes.steps, [])) as answer:
            await anext(answer)
            return loop.time() - began, fakes.units

    assert run(work()) == (pytest.approx(1), 1)


@pytest.mark.parametrize("script", ["?", "!", ""])
def test_nothing_before_the_first_piece_returns_to_the_coordinator(script):
    fakes = Fakes([alone("a"), alone("b")], a=script, b="fine")
    pieces, history, error = run(read(fakes))
    assert (pieces, error) == (["fine"], None)
    assert [(entry.kind, entry.step) for entry in history[1:]] == [("failed", "a"), ("answer", "b")]


def test_an_error_after_the_first_piece_ends_visibly_without_a_second_answer():
    fakes = Fakes([alone("a"), "another"], a="x|!")
    pieces, history, error = run(read(fakes))
    assert pieces == ["x"] and fakes.asked == 1
    assert isinstance(error, AnswerBroken) and error.step == "a"
    assert isinstance(error.__cause__, RuntimeError)
    assert history[-1] == Entry("answer", "x", "a", complete=False)


def test_nothing_found_after_the_first_piece_is_an_error_too():
    fakes = Fakes([alone("a")], a="x|?")
    assert isinstance(run(read(fakes))[2], AnswerBroken)


def test_several_delegations_never_stream_even_if_each_claims_to_answer():
    calls = [*alone("a"), *alone("b")]
    fakes = Fakes([calls, "both"], a="x", b="!")
    pieces, history, _ = run(read(fakes))
    assert pieces == ["both"]
    assert [entry.kind for entry in history] == ["user", "result", "failed", "answer"]


def test_parallel_delegations_run_at_the_same_time():
    async def work():
        fakes = Fakes([[Delegation("a", "q"), Delegation("b", "q")], "end"], a="x|y", b="x|y")
        began = asyncio.get_running_loop().time()
        await read(fakes)
        return asyncio.get_running_loop().time() - began

    assert run(work()) == pytest.approx(3)


def test_without_the_declaration_the_output_returns_and_unknown_steps_fail():
    fakes = Fakes([[Delegation("a", "q")], alone("nowhere"), "done"], a="x")
    pieces, history, _ = run(read(fakes))
    assert pieces == ["done"]
    assert [entry.kind for entry in history] == ["user", "result", "failed", "answer"]


def test_one_check_applies_to_the_own_and_to_the_passed_on_output():
    async def no_secrets(pieces):
        async for piece in pieces:
            if piece == "bad":
                raise RuntimeError("not allowed")
            yield piece.upper()

    for decisions in ([alone("a")], ["x|y"]):
        fakes = Fakes(decisions, a="x|y")
        pieces, history, _ = run(read(fakes, check=no_secrets))
        assert pieces == ["X", "Y"] and history[-1].text == "XY"
    # refused before anything was sent: the coordinator tries again, and is checked too
    fakes = Fakes([alone("a"), "bad"], a="bad|y")
    pieces, history, error = run(read(fakes, check=no_secrets))
    assert pieces == [] and str(error) == "not allowed"
    assert [entry.kind for entry in history] == ["user", "failed"]
    # refused later: the answer ends visibly
    fakes = Fakes([alone("a")], a="x|bad|z")
    pieces, _, error = run(read(fakes, check=no_secrets))
    assert pieces == ["X"] and isinstance(error, AnswerBroken) and fakes.units == 2


def test_no_answer_after_the_last_round():
    fakes = Fakes([alone("a"), alone("a")], a="?")
    assert isinstance(run(read(fakes, max_rounds=2))[2], NoAnswer)
    with pytest.raises(ValueError):
        run(read(fakes, max_rounds=0))


def test_a_consumer_that_leaves_closes_the_step_and_keeps_what_was_sent():
    async def work():
        fakes, history = Fakes([alone("a")], a="x|y|z"), []
        async with aclosing(coordinate(fakes.decide, fakes.steps, history)) as answer:
            await anext(answer)
        return fakes.opened, fakes.closed, fakes.units, history

    assert run(work()) == (1, 1, 1, [Entry("answer", "x", "a", complete=False)])


@pytest.mark.parametrize("decision", [alone("a"), [Delegation("a", "q"), Delegation("a", "q")]])
def test_cancellation_passes_and_closes_every_step(decision):
    async def work():
        fakes = Fakes([decision], a="x|y|z")
        task = asyncio.create_task(read(fakes))
        await asyncio.sleep(1.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return fakes.opened - fakes.closed

    assert run(work()) == 0


def test_random_rounds_give_the_same_answers_as_the_baseline():
    pick = random.Random(7)

    async def work():
        for _ in range(100):
            pieces = [pick.choice(["a", "b", "c", ""]) for _ in range(pick.randint(1, 5))]
            script, text = "|".join(pieces), "".join(pieces)
            ours = Fakes([alone("s"), "end"], s=script)
            usual = Fakes([alone("s"), text or "end"], s=script)
            first = "".join((await read(ours))[0])
            second = "".join((await read(usual, baseline.coordinate_and_rewrite))[0])
            assert first == second == (text or "end")

    run(work())
