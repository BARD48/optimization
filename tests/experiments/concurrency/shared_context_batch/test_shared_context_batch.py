import asyncio
import random

import pytest

from experiments.concurrency.shared_context_batch import NoUsableAnswer, ask_together, baseline
from velopt.bench.virtual_time import run_virtual


class Service:
    """Answers in capitals; ``spoil(pairs)`` may change the answer to a group."""

    def __init__(self, spoil=lambda pairs: pairs, bad=(), seconds=1.0):
        self.spoil, self.bad, self.seconds = spoil, bad, seconds
        self.calls, self.running, self.peak = [], 0, 0

    async def __call__(self, context, numbered):
        assert context == "context"
        self.calls.append(list(numbered.values()))
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            await asyncio.sleep(self.seconds)
        finally:
            self.running -= 1
        for question in numbered.values():
            if question in self.bad:
                raise OSError(question)
        pairs = [(name, question.upper()) for name, question in numbered.items()]
        return self.spoil(pairs) if len(pairs) > 1 else pairs


def ask(service, questions, **options):
    return run_virtual(ask_together("context", questions, service, **options), strict=True)


def answers(replies):
    return [reply.answer for reply in replies]


def test_the_context_is_sent_once_for_each_group():
    service = Service(spoil=lambda pairs: pairs[::-1])
    replies = ask(service, list("abcdefg"), group=3)
    assert answers(replies) == list("ABCDEFG")
    assert sorted(service.calls) == [["a", "b", "c"], ["d", "e", "f"], ["g"]]
    assert [reply.together for reply in replies] == [True] * 6 + [False]


@pytest.mark.parametrize(
    ("spoil", "again"),
    [
        (lambda pairs: pairs[1:], ["a"]),
        (lambda pairs: [], ["a", "b", "c"]),
        (lambda pairs: [*pairs, ("2", "other")], ["b"]),
        (lambda pairs: [*pairs, pairs[2]], ["c"]),
        (lambda pairs: [*pairs, ("7", "nobody asked"), ("x", "?")], []),
        (lambda pairs: [("0", "A"), *pairs[1:]], ["a"]),
        (lambda pairs: [(int(name), answer) for name, answer in pairs], ["a", "b", "c"]),
        (lambda pairs: ["not a pair at all"], ["a", "b", "c"]),
        (lambda pairs: [([], "x")], ["a", "b", "c"]),
        (lambda pairs: None, ["a", "b", "c"]),
    ],
)
def test_what_does_not_match_is_asked_alone(spoil, again):
    service = Service(spoil=spoil)
    replies = ask(service, list("abc"))
    assert answers(replies) == list("ABC")
    assert sorted(service.calls[1:]) == [[question] for question in again]
    assert [
        question for question, reply in zip("abc", replies, strict=True) if not reply.together
    ] == again


def test_one_bad_question_does_not_lose_its_group():
    service = Service(bad=("c",))
    replies = ask(service, list("abcdef"), group=3)
    assert answers(replies) == ["A", "B", None, "D", "E", "F"]
    assert isinstance(replies[2].error, OSError) and str(replies[2].error) == "c"
    assert [reply.error for reply in replies if reply.answer] == [None] * 5
    assert service.calls.count(["c"]) == 1


def test_nothing_is_asked_three_times():
    calls = []

    async def silent(context, numbered):
        calls.append(len(numbered))
        return []

    replies = ask(silent, list("abcde"), group=4)
    assert all(isinstance(reply.error, NoUsableAnswer) for reply in replies)
    assert sorted(calls) == [1, 1, 1, 1, 1, 4]


@pytest.mark.parametrize("in_flight", [1, 3])
def test_the_number_of_calls_at_a_time_is_bounded(in_flight):
    service = Service(spoil=lambda pairs: pairs[2:])
    replies = ask(service, [f"q{n}" for n in range(60)], group=6, in_flight=in_flight)
    assert answers(replies) == [f"Q{n}" for n in range(60)]
    assert service.peak == in_flight and max(map(len, service.calls)) == 6


def test_nothing_one_question_and_equal_questions():
    service = Service()
    assert ask(service, []) == [] and service.calls == []
    assert answers(ask(service, ["a"])) == ["A"]
    assert answers(ask(service, ["a", "a", "b", "a"])) == ["A", "A", "B", "A"]


@pytest.mark.parametrize("spoiled", [False, True])
def test_a_cancellation_ends_all_calls(spoiled):
    async def main():
        service = Service(spoil=(lambda pairs: []) if spoiled else (lambda pairs: pairs))
        asking = asyncio.create_task(ask_together("context", list("abcdefgh"), service, group=4))
        await asyncio.sleep(1.5 if spoiled else 0.5)
        assert service.running == (4 if spoiled else 2)
        asking.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asking
        assert service.running == 0

    run_virtual(main(), strict=True)


@pytest.mark.parametrize("seed", range(10))
def test_whatever_the_service_does_the_right_answers_come_back(seed):
    pick = random.Random(seed)

    def spoil(pairs):
        pick.shuffle(pairs)
        kind = pick.randrange(5)
        if kind == 0:
            raise OSError("group")
        if kind == 1:
            return pairs[pick.randrange(len(pairs)) :]
        if kind == 2:
            return pairs + [(pick.choice("123456789"), "wrong") for _ in range(3)]
        return pairs

    questions = [f"q{pick.randrange(50)}" for _ in range(pick.randrange(80))]
    # Nobody can notice an answer under the wrong identifier, so wrong ones here are always doubles.
    replies = ask(Service(spoil=spoil), questions, group=9)
    usual = run_virtual(baseline.ask_each("context", questions, Service()), strict=True)
    assert len(replies) == len(questions)
    assert answers(replies) == answers(usual) == [question.upper() for question in questions]


@pytest.mark.parametrize("options", [{"group": 0}, {"in_flight": 0}])
def test_wrong_arguments(options):
    with pytest.raises(ValueError, match="at least 1"):
        ask(Service(), ["a"], **options)
