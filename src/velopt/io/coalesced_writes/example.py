"""Send a text word by word, and count how often the socket is used."""

from __future__ import annotations

import asyncio

from velopt.bench.data import words
from velopt.io.coalesced_writes import WriteCoalescer


async def _show() -> None:
    crumbs = [f"{word} ".encode() for word in words(1000)]
    pieces: list[bytes] = []

    async def send(data: bytes) -> None:
        pieces.append(data)

    async with WriteCoalescer(send, max_bytes=1024, max_delay=0.005) as out:
        for crumb in crumbs:
            await out.write(crumb)
        print(f"{len(crumbs)} writes became {len(pieces)} sends so far")
        await out.write(b"urgent")
        await out.flush()
        print(f"after a flush nothing waits: last piece ends with {pieces[-1][-6:]!r}")
        await out.write(b"!")
    print(f"closing sent the rest, {pieces[-1]!r}")
    print(f"same bytes: {b''.join(pieces) == b''.join(crumbs) + b'urgent!'}")


def main() -> None:
    asyncio.run(_show())


if __name__ == "__main__":
    main()
