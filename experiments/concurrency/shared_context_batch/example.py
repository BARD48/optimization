"""Six questions about one text; the service loses one answer and doubles another."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping

from experiments.concurrency.shared_context_batch import ask_together, baseline

CONTEXT = "The shop opens at nine. " * 50
QUESTIONS = ["When?", "Where?", "Who?", "Why?", "How?", "What?"]


async def demonstrate() -> None:
    calls: list[int] = []

    async def service(context: str, numbered: Mapping[str, str]) -> list[tuple[str, str]]:
        calls.append(len(context) + sum(map(len, numbered.values())))
        pairs = [(name, question.upper()) for name, question in numbered.items()]
        if len(pairs) > 1:
            pairs = [*pairs[1:], pairs[-1], ("99", "nobody asked")]
        return pairs

    for name, way in (("one by one", baseline.ask_each), ("together", ask_together)):
        calls.clear()
        replies = await way(CONTEXT, QUESTIONS, service)
        print(f"{name}: {[reply.answer for reply in replies]}")
        print(f"    {len(calls)} calls, {sum(calls):,} characters sent")
        print(f"    answered in a group: {sum(reply.together for reply in replies)}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
