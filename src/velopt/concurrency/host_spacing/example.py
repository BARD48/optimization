"""Five requests to three hosts, with a pause between two requests to the same one."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.host_spacing import PerKeySpacing, baseline


async def crawl(spacing: PerKeySpacing | baseline.GlobalSpacing) -> list[str]:
    started, log = time.monotonic(), []

    async def fetch(host: str) -> None:
        await spacing.wait(host)
        log.append(f"{host} at {time.monotonic() - started:.2f}")

    await asyncio.gather(*(fetch(host) for host in ("red", "red", "red", "green", "blue")))
    return log


async def demonstrate() -> None:
    for name, spacing in (
        ("one global pause", baseline.GlobalSpacing(0.1)),
        ("a pause per host", PerKeySpacing(0.1)),
    ):
        print(f"{name}: {', '.join(await crawl(spacing))}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
