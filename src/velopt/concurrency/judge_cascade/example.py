"""Is it spam? Six messages and three ways to find out before asking the expensive judge."""

from __future__ import annotations

import asyncio

from velopt.concurrency.judge_cascade import Cascade

IMPRESSION = {"win money now": 0.98, "lunch at one?": 0.03, "your invoice": 0.55}


async def ask_the_expert(message: str) -> bool:
    print(f"    the expert reads {message!r}")
    await asyncio.sleep(0.01)
    return "money" in message


async def quick_look(message: str) -> float:
    return IMPRESSION[message]


async def demonstrate() -> None:
    cascade = Cascade(
        ask_the_expert,
        cheap=quick_look,
        band=(0.1, 0.9),
        rule=lambda message: False if not message else None,
    )
    for message in ("", "win money now", "lunch at one?", "your invoice", "your invoice", "hello"):
        print(f"{message!r}: spam={await cascade.judge(message)}")
    print(cascade.counts)


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
