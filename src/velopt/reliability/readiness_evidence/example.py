"""Ask a small service whether it is ready, in good times and in bad ones."""

from __future__ import annotations

import asyncio

from velopt.reliability.readiness_evidence import Readiness, Saturated


async def show() -> None:
    now = [0.0]
    trouble: list[Exception | None] = [None]
    checks = 0

    async def check_database() -> None:
        nonlocal checks
        checks += 1
        await asyncio.sleep(0)
        if trouble[0]:
            raise trouble[0]

    readiness = Readiness({"database": check_database}, clock=lambda: now[0])

    async def probe(title: str) -> None:
        before = checks
        reports = await asyncio.gather(*(readiness.report() for _ in range(5)))
        state = reports[0].dependencies["database"]
        age = "never" if state.age is None else f"{state.age:.0f} s ago"
        print(
            f"{title:<34} ready={reports[0].ready!s:<5} {state.state:<11} success {age:<9}", end=""
        )
        print(f" checks for 5 probes: {checks - before}")

    await probe("just started")
    now[0] += 8
    await probe("8 s later")
    now[0] += 30
    readiness.saw("database")  # a request has used it
    await probe("30 s later, after a real request")
    now[0] += 20
    trouble[0] = Saturated("all connections are in use")
    await probe("20 s later, the pool is full")
    now[0] += 20
    trouble[0] = TimeoutError()
    await probe("20 s later, no answer in time")
    now[0] += 20
    await probe("20 s later, still no answer")
    trouble[0] = ConnectionRefusedError("nobody listens")
    now[0] += 5
    await probe("5 s later, the server is gone")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
