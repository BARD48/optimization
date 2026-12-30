"""A coordinator passes a question to a specialist whose text is already the answer."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, AsyncIterator, Sequence

from velopt.concurrency.final_delegation import Delegation, Entry, NothingFound, coordinate


async def manual(question: str) -> AsyncIterator[str]:
    if "kettle" not in question:
        raise NothingFound("the manual is about kettles")
    for word in ("Press ", "the ", "lid ", "until ", "it ", "clicks."):
        await asyncio.sleep(0.01)
        yield word


async def decide(history: Sequence[Entry]) -> Sequence[Delegation] | AsyncIterable[str]:
    if history[-1].kind == "user":
        return [Delegation("manual", history[-1].text, answers_alone=True)]

    async def own() -> AsyncIterator[str]:
        yield f"I cannot look that up ({history[-1].text})."

    return own()


async def demonstrate() -> None:
    for question in ("How does the kettle close?", "How does the toaster close?"):
        history = [Entry("user", question)]
        pieces = [piece async for piece in coordinate(decide, {"manual": manual}, history)]
        print(f"{question}\n  {''.join(pieces)}\n  answered by {history[-1].step or 'coordinator'}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
