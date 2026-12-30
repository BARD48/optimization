"""Twelve calls against a quota of four in a window, printed with their start times."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.rate_window import MinuteQuota, QuotaRefused


async def demonstrate() -> None:
    quota = MinuteQuota(4, window=0.2)
    started = time.monotonic()
    refused_once = False

    async def ask(number: int) -> int:
        nonlocal refused_once
        after = time.monotonic() - started
        if number == 5 and not refused_once:
            refused_once = True
            print(f"{after:5.2f} s  call {number:2} is refused and keeps its place")
            raise QuotaRefused(retry_after=0.1)
        print(f"{after:5.2f} s  call {number:2}")
        return number

    async def one(number: int) -> int:
        return await quota.call("provider", lambda: ask(number))

    answers = await asyncio.gather(*(one(number) for number in range(12)))
    print(f"all answered, in order: {answers == list(range(12))}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
