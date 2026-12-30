"""Stop a small service that has one request in flight and one step that hangs."""

from __future__ import annotations

import asyncio

from velopt.reliability.graceful_shutdown import Shutdown, Stopping


async def service() -> None:
    shutdown = Shutdown(budget=1.0, drain_delay=0.05)

    async def close_pool() -> None:
        print("  pool closed")

    async def flush_metrics() -> None:
        raise ConnectionError("collector is down")

    async def leave_cluster() -> None:
        await asyncio.sleep(3600)

    shutdown.add("metrics", flush_metrics, timeout=0.2)
    shutdown.add("cluster", leave_cluster, timeout=0.1)
    shutdown.add("pool", close_pool, timeout=0.2)

    async def request() -> None:
        with shutdown.work():
            await asyncio.sleep(0.1)
            print("  the running request was finished")

    running = asyncio.create_task(request())
    await asyncio.sleep(0)
    print(f"ready: {shutdown.ready}")
    shutdown.request()  # in a real service a signal does this: with shutdown.listen(): ...
    print(f"ready: {shutdown.ready}")
    report = await shutdown.run()
    await running
    for step in report.steps:
        reason = f" ({step.error})" if step.error else ""
        print(f"{step.name:<8} {step.outcome}{reason}")
    print(f"within the budget: {report.seconds <= shutdown.budget}, clean: {report.clean}")
    try:
        with shutdown.work():
            print("not reached")
    except Stopping as refusal:
        print(f"new work: {refusal}")


def main() -> None:
    asyncio.run(service())


if __name__ == "__main__":
    main()
