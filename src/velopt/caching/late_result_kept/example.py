"""A report that takes longer than its first reader waits."""

from __future__ import annotations

import asyncio

from velopt.caching.late_result_kept import LateResults


async def _run() -> None:
    started, may_end = [0], asyncio.Event()

    async def report() -> str:
        started[0] += 1
        await may_end.wait()  # a slow query
        return "42 pages"

    async with LateResults[str](work_limit=30, keep_for=600) as results:

        async def ask(patience: float) -> str:
            return await results.get(
                "2030", report, scope="team a", patience=patience, fallback="not ready, ask again"
            )

        print(f"first reader:  {await ask(0.02)}; still running: {results.running}")
        second = asyncio.create_task(ask(5))
        await asyncio.sleep(0)
        may_end.set()
        print(f"second reader: {await second} (joined the same work)")
        print(f"third reader:  {await ask(0)} (at once)")
        print(f"the report was started {started[0]} time")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
