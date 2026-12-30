"""The usual way: a tool step. One run to learn the expressions, one more with their values."""

from __future__ import annotations

from collections.abc import AsyncIterable, Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolStep:
    """The text and how many times the producer ran for it."""

    text: str
    runs: int


async def with_tool_step(
    produce: Callable[[], AsyncIterable[str]],
    requests: Callable[[str], Sequence[str]],
    answer: Callable[[Sequence[str]], AsyncIterable[str]],
    evaluate: Callable[[str], str],
) -> ToolStep:
    """Run ``produce``; if it asks for values, compute them and run ``answer`` with them.

    ``requests(text)`` finds the expressions the first run asked for. Without one, the first text
    is the answer. Nothing can be shown before the run that writes the answer.
    """
    first = "".join([chunk async for chunk in produce()])
    asked = requests(first)
    if not asked:
        return ToolStep(first, 1)
    values = [evaluate(expression) for expression in asked]
    return ToolStep("".join([chunk async for chunk in answer(values)]), 2)
