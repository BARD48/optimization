"""A coordinator loop in which one delegated step may answer for the coordinator.

A coordinator reads a request, hands it to a specialised step, gets back a finished text, and then
writes that text once more. The second writing costs as much as the first, and the caller sees
nothing until it begins. Here a delegation can declare that its step alone answers the whole
request. If it is the only delegation of the round, the output of the step goes straight to the
caller, through the same check as the coordinator's own output, and the loop ends.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Mapping,
    Sequence,
)
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class Delegation:
    """Hand ``request`` to the step named ``step``.

    ``answers_alone`` declares that the output of this step, as it is, answers the whole request.
    It counts only if this is the only delegation of its round.
    """

    step: str
    request: str
    answers_alone: bool = False


@dataclass(frozen=True)
class Entry:
    """One line of the history.

    ``answer`` is what was sent to the caller, character for character; ``complete`` is false if it
    broke off. ``result`` is the output of a step that the coordinator still has to use, ``failed``
    says why a step gave none. ``user`` is for the caller's own requests.
    """

    kind: Literal["user", "answer", "result", "failed"]
    text: str
    step: str | None = None
    complete: bool = True


class NothingFound(Exception):
    """A step raises this, before its first output, to say that it has nothing."""


class AnswerBroken(Exception):
    """The answer broke off after part of it was sent. ``step`` is ``None`` for the coordinator."""

    def __init__(self, step: str | None) -> None:
        super().__init__(f"the answer of {step or 'the coordinator'} broke off")
        self.step = step


class NoAnswer(Exception):
    """All rounds were used and no answer was written."""


Step = Callable[[str], AsyncIterable[str]]
Check = Callable[[AsyncIterator[str]], AsyncIterable[str]]
Decide = Callable[[Sequence[Entry]], Awaitable[Sequence[Delegation] | AsyncIterable[str]]]


async def coordinate(
    decide: Decide,
    steps: Mapping[str, Step],
    history: list[Entry],
    *,
    check: Check | None = None,
    max_rounds: int = 4,
) -> AsyncGenerator[str, None]:
    """Yield the answer to the request at the end of ``history``.

    Each round awaits ``decide(history)``. It returns either the coordinator's own answer, as an
    async iterable of texts, or the delegations to run.

    * One delegation with ``answers_alone``: the output of the step is the answer. If the step
      fails, raises :class:`NothingFound` or ends with no output **before anything was sent**, this
      is noted as ``failed`` and the next round can try something else.
    * Otherwise the steps run at the same time, nothing is sent, and their outputs are added to the
      history as ``result`` or ``failed`` for the next round.

    ``check`` is the one place for filters and post-processing. It wraps the coordinator's own
    output and a passed-on output alike; results that go back to the coordinator are not sent and
    not checked. After the first piece was sent, an error of the step or of ``check`` raises
    :class:`AnswerBroken`; nothing else is appended to the answer. What was sent is added to
    ``history`` as an ``answer``, also when it broke off or the consumer left. Empty pieces are
    dropped. Close the generator (``contextlib.aclosing``) if you stop early.

    Errors of ``decide``, and errors of the coordinator's own answer before its first piece, are
    raised as they are. :class:`NoAnswer` after ``max_rounds`` rounds without an answer. For one
    event loop; ``history`` belongs to this call while it runs.
    """
    if max_rounds < 1:
        raise ValueError("max_rounds must be at least 1")
    for _ in range(max_rounds):
        decision = await decide(history)
        step: str | None = None
        if isinstance(decision, AsyncIterable):

            def source(own: AsyncIterable[str] = decision) -> AsyncIterable[str]:
                return own

        elif len(decision) == 1 and decision[0].answers_alone and decision[0].step in steps:
            call = decision[0]
            step = call.step

            def source(call: Delegation = call) -> AsyncIterable[str]:  # type: ignore[misc]
                return steps[call.step](call.request)

        else:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(_collect(steps, call)) for call in decision]
            history.extend(task.result() for task in tasks)
            continue

        sent: list[str] = []
        complete = False
        failure: Exception | None = None
        opened: list[Any] = []
        try:
            try:
                items = aiter(source())
                opened.append(items)
                if check is not None:
                    items = aiter(check(items))
                    opened.append(items)
                while True:
                    try:
                        piece = await anext(items)
                    except StopAsyncIteration:
                        complete = True
                        break
                    if piece:
                        sent.append(piece)
                        yield piece
            except Exception as error:
                if sent:
                    raise AnswerBroken(step) from error
                if step is None:
                    raise
                failure = error
        finally:
            if sent or (complete and step is None):
                history.append(Entry("answer", "".join(sent), step, complete))
            for items in reversed(opened):
                await _close(items)
        if sent or step is None:
            return
        history.append(Entry("failed", _why(failure), step))
    raise NoAnswer(f"no answer after {max_rounds} rounds")


async def _collect(steps: Mapping[str, Step], call: Delegation) -> Entry:
    if call.step not in steps:
        return Entry("failed", "there is no such step", call.step)
    items: AsyncIterator[str] | None = None
    try:
        items = aiter(steps[call.step](call.request))
        text = "".join([piece async for piece in items])
    except Exception as error:
        return Entry("failed", _why(error), call.step)
    finally:
        await _close(items)
    return Entry("result", text, call.step) if text else Entry("failed", _why(None), call.step)


def _why(error: Exception | None) -> str:
    if error is None:
        return "nothing found"
    if isinstance(error, NothingFound):
        return f"nothing found: {error}" if str(error) else "nothing found"
    return f"{type(error).__name__}: {error}"


async def _close(items: object) -> None:
    close = getattr(items, "aclose", None)
    if close is not None:
        with contextlib.suppress(Exception):  # it says nothing about the output
            await close()
