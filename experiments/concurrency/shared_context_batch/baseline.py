"""The usual way: a call of its own for each question, each with the whole context."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from experiments.concurrency.shared_context_batch.optimized import Ask, NoUsableAnswer, Reply


async def ask_each(
    context: str, questions: Sequence[str], ask: Ask, *, in_flight: int = 4
) -> list[Reply]:
    """No answer can be mistaken for another one, and no question sees another one."""
    slots = asyncio.Semaphore(in_flight)

    async def one(question: str) -> Reply:
        try:
            async with slots:
                pairs = list(await ask(context, {"1": question}))
            if [name for name, _ in pairs] != ["1"]:
                raise NoUsableAnswer("no single answer")
            return Reply(pairs[0][1])
        except Exception as error:
            return Reply(None, error)

    return list(await asyncio.gather(*(one(question) for question in questions)))
