"""Words sent one by one over a local socket, each at once or joined."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.io.coalesced_writes.baseline import EagerWriter
from velopt.io.coalesced_writes.optimized import WriteCoalescer

Writer = Callable[..., EagerWriter | WriteCoalescer]


@dataclass(frozen=True)
class Outcome:
    received: bytes
    sends: int


async def transfer(crumbs: list[bytes], make: Writer) -> Outcome:
    """Send the crumbs to a local server, which collects them until the connection closes."""
    arrived: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()

    async def collect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        arrived.set_result(await reader.read())
        writer.close()

    server = await asyncio.start_server(collect, "127.0.0.1", 0)
    async with server:
        _, stream = await asyncio.open_connection(*server.sockets[0].getsockname())
        sends = 0

        async def send(data: bytes) -> None:
            nonlocal sends
            sends += 1
            stream.write(data)
            await stream.drain()

        async with make(send) as out:
            for crumb in crumbs:
                await out.write(crumb)
        stream.write_eof()
        received = await arrived
        stream.close()
        await stream.wait_closed()
    return Outcome(received, sends)


def _run(make: Writer) -> Callable[[list[bytes]], Outcome]:
    return lambda crumbs: asyncio.run(transfer(crumbs, make))


def _crumbs(count: int) -> list[bytes]:
    return [f"{word} ".encode() for word in words(count)]


SUITE = Suite(
    technique="io.coalesced_writes",
    variants=(
        Variant("each at once", _run(EagerWriter)),
        Variant("joined", _run(WriteCoalescer)),
    ),
    datasets={
        "small": lambda: _crumbs(300),
        "medium": lambda: _crumbs(3_000),
        "large": lambda: _crumbs(15_000),
    },
    equivalent=lambda expected, result: expected.received == result.received,
    observe=lambda result: {"sends": result.sends, "bytes": len(result.received)},
    notes="both ends run in this process; the bytes received must be the same",
)
