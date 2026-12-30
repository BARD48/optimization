"""Two clients ask for the same slow answer, and one of them leaves."""

from __future__ import annotations

import asyncio
from typing import Any

from velopt.concurrency.cancel_on_disconnect import ClientChannel, ClientGone, run_while_connected


async def handle(name: str, leaves_after: float | None) -> None:
    async def receive() -> dict[str, Any]:  # what an ASGI server passes to the application
        if leaves_after is None:
            await asyncio.Event().wait()
        await asyncio.sleep(leaves_after or 0)
        return {"type": "http.disconnect"}

    done = 0

    async def slow_answer() -> str:
        nonlocal done
        for _ in range(10):
            await asyncio.sleep(0.01)
            done += 1
        return "the answer"

    try:
        print(f"{name}: got {await run_while_connected(ClientChannel(receive), slow_answer)!r}")
    except ClientGone as error:
        print(f"{name}: {error}")
    print(f"    all of the work was done: {done == 10}")


def main() -> None:
    asyncio.run(handle("patient client  ", None))
    asyncio.run(handle("impatient client", 0.035))


if __name__ == "__main__":
    main()
