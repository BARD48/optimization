"""Four clients ask for the same report, and the first one hangs up."""

from __future__ import annotations

import asyncio

from velopt.concurrency.follower_recompute import baseline, guarded_shared


async def demonstrate() -> None:
    for name, decorator in (("shared await", baseline.shared_await), ("guarded", guarded_shared)):
        computed = 0

        async def report(month: str) -> str:
            nonlocal computed
            computed += 1
            await asyncio.sleep(0.02)
            return f"report for {month}"

        shared = decorator(report)
        clients = [asyncio.ensure_future(shared("May")) for _ in range(4)]
        await asyncio.sleep(0.01)
        clients[0].cancel()
        await asyncio.wait(clients)
        ends = ["nothing" if client.cancelled() else client.result() for client in clients]
        print(f"{name}: computed {computed} time(s)")
        print(f"    client 0 hung up; the others got: {', '.join(ends[1:])}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
