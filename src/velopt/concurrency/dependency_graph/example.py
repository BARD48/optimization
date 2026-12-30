"""A small report: three sources, two of which can load at the same time."""

from __future__ import annotations

import asyncio
import time

from velopt.concurrency.dependency_graph import SKIPPED, GraphError, Step, baseline, run_graph


async def load(name: str) -> str:
    await asyncio.sleep(0.04)
    return name


async def join(*parts: str) -> str:
    await asyncio.sleep(0.04)
    return "+".join(parts)


async def nothing_new() -> object:
    return SKIPPED


STEPS = {
    "orders": Step(lambda: load("orders")),
    "customers": Step(lambda: load("customers")),
    "report": Step(join, ("orders", "customers")),
    "prices": Step(nothing_new),
    "price list": Step(join, ("prices",)),
}


async def demonstrate() -> None:
    for name, runner in (("in series", baseline.run_graph), ("when ready", run_graph)):
        started = time.perf_counter()
        outputs = await runner(STEPS)
        print(f"{name:10} {(time.perf_counter() - started) * 1000:4.0f} ms  {outputs}")
    try:
        await run_graph({"egg": Step(join, ("hen",)), "hen": Step(join, ("egg",))})
    except GraphError as error:
        print(f"refused before the start: {error}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
