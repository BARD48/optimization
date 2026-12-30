"""A client that asks a slow service as rarely as possible and reads its large answers cheaply.

Sixty tasks want the usage figure of three accounts. Equal requests under way are joined, finished
answers are kept for a minute, connections are used again, and of each large answer only the one
wanted member is built.

    python examples/cached_client.py
"""

from __future__ import annotations

import asyncio
import json
import time

from velopt.bench.data import records
from velopt.bench.servers import LocalServer
from velopt.caching import SingleFlight, TTLCache
from velopt.io import ConnectionPool
from velopt.serialization import extract_field

ACCOUNTS = ("north", "south", "west")
_MISSING = object()


def service(request: object) -> bytes:
    """Slow, and its answers carry far more than anybody here asks for."""
    time.sleep(0.05)
    return json.dumps({"history": records(400), "usage": {"units": 1234}}).encode()


class UsageClient:
    def __init__(self, pool: ConnectionPool, server: LocalServer) -> None:
        self._pool, self._server = pool, server
        self._known: TTLCache[str, int] = TTLCache(max_entries=1000, ttl=60)
        self._flights: SingleFlight[str, int] = SingleFlight()

    async def units(self, account: str) -> int:
        known = self._known.get(account, _MISSING)
        if known is not _MISSING:
            return known
        return await self._flights.do(account, lambda: self._load(account))

    async def _load(self, account: str) -> int:
        url = self._server.url(f"/accounts/{account}")
        answer = await asyncio.to_thread(self._pool.request, "GET", url)
        units = extract_field(answer.body, "usage")["units"]
        self._known.set(account, units)
        return units


async def run(client: UsageClient) -> int:
    first = await asyncio.gather(*(client.units(ACCOUNTS[n % 3]) for n in range(30)))
    later = await asyncio.gather(*(client.units(ACCOUNTS[n % 3]) for n in range(30)))
    return len(first) + len(later)


def main() -> None:
    with LocalServer(service) as server, ConnectionPool(per_server=2) as pool:
        answers = asyncio.run(run(UsageClient(pool, server)))
        print(f"{answers} answers from {server.requests} requests")
        print(f"over {server.connections} connections")


if __name__ == "__main__":
    main()
