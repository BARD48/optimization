"""Delays that belong to one request, and delays that hit all of them."""

from __future__ import annotations

import asyncio
import time

from experiments.concurrency.hedged_request import hedged_request


async def demonstrate() -> None:
    for name, shared in (("one server is slow", False), ("everything stands still", True)):
        sent, started = 0, time.perf_counter()

        async def send(shared: bool = shared, started: float = started) -> str:
            nonlocal sent
            sent += 1
            unlucky = sent == 1 or shared
            await asyncio.sleep(0.2 - (time.perf_counter() - started) if unlucky else 0.01)
            return "answer"

        await hedged_request(send, delay=0.05)
        taken = (time.perf_counter() - started) * 1000
        print(f"{name:24} answer after {taken:4.0f} ms, {sent} requests sent")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
