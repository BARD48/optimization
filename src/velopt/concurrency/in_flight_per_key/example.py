"""One client sends forty requests at once, three others send one each."""

from __future__ import annotations

import asyncio

from velopt.concurrency.in_flight_per_key import PerKeyLimit, TooManyInFlight
from velopt.concurrency.in_flight_per_key.baseline import NoKeyLimit


async def visit(limit: PerKeyLimit | NoKeyLimit) -> tuple[int, int]:
    """The place in the order at which the last quiet client was served, and the refusals."""
    slots, served, refused = asyncio.Semaphore(2), [], 0

    async def request(client: str) -> None:
        nonlocal refused
        try:
            with limit.admit(client):  # first the client's own limit, then the one for all
                async with slots:
                    await asyncio.sleep(0)
                    served.append(client)
        except TooManyInFlight:
            refused += 1

    clients = ["greedy"] * 40 + ["anna", "ben", "carla"]
    await asyncio.gather(*(request(client) for client in clients))
    return max(served.index(name) + 1 for name in ("anna", "ben", "carla")), refused


async def show() -> None:
    for name, limit in (("only a limit for all", NoKeyLimit()), ("4 for each key", PerKeyLimit(4))):
        place, refused = await visit(limit)
        print(f"{name:21} the last quiet client is served as number {place:2}, {refused} refused")
    try:
        limit = PerKeyLimit(1, retry_after=2.5)
        with limit.admit("anna"), limit.admit("anna"):
            print("not reached")
    except TooManyInFlight as error:
        print(f"refusal: {error}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
