"""Questions about the same long context, several in one call.

If every question is sent on its own, the context travels, and is read, once for each of them. Here
a group of questions goes out behind one copy of it. Each question has an identifier, and the
answers are matched by it, because nobody guarantees their number or their order. Whatever cannot
be matched without doubt is asked again on its own.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

#: ``ask(context, {id: question, ...})`` returns pairs of an identifier and an answer.
Ask = Callable[[str, Mapping[str, str]], Awaitable[Iterable[tuple[str, str]]]]


class NoUsableAnswer(Exception):
    """A question was asked alone, and the answer did not carry its identifier exactly once."""


@dataclass(frozen=True)
class Reply:
    """An answer, or the error of the last attempt. ``together`` if it came from a group."""

    answer: str | None
    error: Exception | None = None
    together: bool = False


def _matched(numbered: Mapping[str, str], pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    """The answers whose identifier was asked for and came exactly once."""
    pairs = list(pairs)
    seen = Counter(identifier for identifier, _ in pairs)
    return {name: answer for name, answer in pairs if name in numbered and seen[name] == 1}


async def ask_together(
    context: str,
    questions: Sequence[str],
    ask: Ask,
    *,
    group: int = 10,
    in_flight: int = 4,
) -> list[Reply]:
    """Return one reply for each question, in their order.

    At most ``group`` questions share a call, and at most ``in_flight`` calls run at a time. A
    question is asked again on its own if its answer is missing or came twice, or if the call of
    its group failed. Answers with an unknown identifier are ignored. Nothing is asked three times,
    and one failure costs no other question its answer.

    An error of ``ask`` ends up in the reply; only a cancellation is raised, after all calls have
    ended. ``ValueError`` for a ``group`` or ``in_flight`` below 1. For one event loop.
    """
    if group < 1 or in_flight < 1:
        raise ValueError("group and in_flight must be at least 1")
    slots = asyncio.Semaphore(in_flight)
    replies: list[Reply | None] = [None] * len(questions)

    async def call(numbered: Mapping[str, str]) -> dict[str, str]:
        async with slots:
            return _matched(numbered, await ask(context, numbered))

    async def alone(place: int) -> None:
        try:
            found = await call({"1": questions[place]})
            if "1" not in found:
                raise NoUsableAnswer(f"no single answer to question {place}")
            replies[place] = Reply(found["1"])
        except Exception as error:
            replies[place] = Reply(None, error)

    async def together(places: range) -> None:
        names = {str(number): place for number, place in enumerate(places, 1)}
        try:
            found = await call({name: questions[place] for name, place in names.items()})
        except Exception:  # each of them gets a chance of its own, and then an error of its own
            found = {}
        for name, answer in found.items():
            replies[names[name]] = Reply(answer, together=True)
        async with asyncio.TaskGroup() as rest:
            for name, place in names.items():
                if name not in found:
                    rest.create_task(alone(place))

    async with asyncio.TaskGroup() as groups:
        for start in range(0, len(questions), group):
            places = range(start, min(start + group, len(questions)))
            groups.create_task(together(places) if len(places) > 1 else alone(start))
    return [reply for reply in replies if reply is not None]
