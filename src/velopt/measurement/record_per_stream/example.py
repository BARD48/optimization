"""Three streams: one ends, one breaks, and one is left by its reader."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing

from velopt.measurement.record_per_stream import StreamRecord, record_stream


async def tokens(count: int, breaks_at: int | None = None) -> AsyncIterator[str]:
    for number in range(count):
        if number == breaks_at:
            raise ConnectionError("the provider hung up")
        await asyncio.sleep(0)
        yield f"word{number} "


async def read_all(records: list[StreamRecord]) -> None:
    async for _ in record_stream(tokens(500), records.append, name="complete answer"):
        pass
    try:
        async for _ in record_stream(tokens(500, 120), records.append, name="broken answer"):
            pass
    except ConnectionError as error:
        print(f"the reader still sees the error: {error}")
    async with aclosing(record_stream(tokens(500), records.append, name="abandoned")) as stream:
        async for piece in stream:
            if piece == "word30 ":
                break


def main() -> None:
    records: list[StreamRecord] = []
    asyncio.run(read_all(records))
    print(f"{sum(record.pieces for record in records)} pieces, {len(records)} records:")
    for record in records:
        first = 1000 * (record.first_after or 0)
        print(
            f"  {record.name:15} {record.outcome:8} {record.pieces:4} pieces, "
            f"{record.size:4} letters, first after {first:.1f} ms {record.error or ''}".rstrip()
        )


if __name__ == "__main__":
    main()
