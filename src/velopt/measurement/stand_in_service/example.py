"""A client that is too eager: the mock is happy with it, the stand-in is not."""

from __future__ import annotations

import asyncio
import http.client
from collections import Counter

from velopt.measurement.stand_in_service import StandInService
from velopt.measurement.stand_in_service.baseline import FixedReply


async def main_async() -> None:
    mock = FixedReply(b"HELLO")
    replies = await asyncio.gather(*(mock.handle(b"hello") for _ in range(12)))
    print("mock:     statuses", dict(Counter(reply.status for reply in replies)))

    service = StandInService(
        bytes.upper, latency=0.05, concurrency=4, per_window=6, window=60, failure_rate=0.2, seed=0
    )
    async with service:
        replies = []
        for _ in range(3):
            replies += await asyncio.gather(*(service.handle(b"hello") for _ in range(4)))
        print("stand-in: statuses", dict(Counter(reply.status for reply in replies)))

        address = await service.start()
        status, wait = await asyncio.to_thread(ask, address)
        print(f"over HTTP: {status}, try again after {wait} s")
    print(service.counts)


def ask(address: str) -> tuple[int, str | None]:
    connection = http.client.HTTPConnection(address.removeprefix("http://"), timeout=5)
    try:
        connection.request("POST", "/v1/anything", b"hello")
        response = connection.getresponse()
        response.read()
        return response.status, response.headers["Retry-After"]
    finally:
        connection.close()


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
