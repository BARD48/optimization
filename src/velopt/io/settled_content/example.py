"""A simulated page that pauses in the middle, read in virtual time."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from velopt.bench.virtual_time import run_virtual
from velopt.io.settled_content import wait_for_settled
from velopt.io.settled_content.baseline import read_after_pause

#: From which second on the page shows what.
STATES = (
    (0.0, "Loading"),
    (0.6, "First part."),
    (1.4, "First part. Second part."),
)


def _reader(start: float) -> Callable[[], Awaitable[str]]:
    clock = asyncio.get_running_loop().time

    async def read() -> str:
        return [text for at, text in STATES if at <= clock() - start][-1]

    return read


async def _show() -> None:
    loop = asyncio.get_running_loop()

    for name, pause in (("after 0.5 s", 0.5), ("after 5 s", 5.0)):
        text = await read_after_pause(_reader(loop.time()), pause)
        print(f"{name:12} {text!r}")

    result = await wait_for_settled(
        _reader(loop.time()), busy=lambda text: text == "Loading", same=4, interval=0.25
    )
    print(f"settled      {result.text!r} after {result.seconds:.2f} s, {result.readings} readings")


def main() -> None:
    run_virtual(_show())


if __name__ == "__main__":
    main()
