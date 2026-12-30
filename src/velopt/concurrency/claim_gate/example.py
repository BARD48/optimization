"""Two claimers fill the queue of a slow stage, with and without looking at it."""

from __future__ import annotations

import asyncio

from velopt.concurrency.claim_gate import BacklogGate, baseline


async def run(name: str, gated: bool) -> None:
    waiting: asyncio.Queue[int] = asyncio.Queue()
    jobs = iter(range(12))
    gate = BacklogGate(waiting.qsize, high=3, low=1) if gated else baseline.AlwaysOpen()
    backlog = []

    async def claimer() -> None:
        while True:
            await gate.ready()
            job = next(jobs, None)
            if job is None:
                return
            await asyncio.sleep(0)  # prepare it
            waiting.put_nowait(job)

    async def slow_stage() -> None:
        for _ in range(12):
            await waiting.get()
            backlog.append(waiting.qsize())
            gate.changed()
            await asyncio.sleep(0.002)

    await asyncio.gather(claimer(), claimer(), slow_stage())
    print(f"{name}: waiting in front of the slow stage: {backlog}")


def main() -> None:
    asyncio.run(run("always claim", gated=False))
    asyncio.run(run("look first  ", gated=True))


if __name__ == "__main__":
    main()
