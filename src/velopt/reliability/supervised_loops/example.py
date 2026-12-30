"""Three loops: one works, one keeps failing, one gets stuck."""

from __future__ import annotations

import asyncio

from velopt.reliability.supervised_loops import Supervisor


async def show() -> None:
    supervisor = Supervisor(
        first_delay=0.01,
        max_delay=0.05,
        watch_every=0.02,
        alarm=lambda name, reason: print(f"ALARM {name}: {reason.split(',')[0].split(' for')[0]}"),
    )
    rounds = 0

    async def refresh() -> None:
        nonlocal rounds
        while True:
            rounds += 1
            await asyncio.sleep(0.01)

    async def clean_up() -> None:
        raise PermissionError("the folder is read-only")

    async def listen() -> None:
        while True:
            supervisor.beat("listen")
            await asyncio.Event().wait()  # an answer that never comes

    supervisor.add("refresh", refresh)
    supervisor.add("clean-up", clean_up)
    supervisor.add("listen", listen, silent_after=0.05)
    async with supervisor:
        await asyncio.sleep(0.4)
        states = supervisor.states()
    print(f"refresh was not disturbed: {rounds > 5 and states['refresh'].starts == 1}")
    print(f"clean-up was started again: {states['clean-up'].starts > 3}")
    print(f"its last error: {states['clean-up'].last_error}")
    print(f"tasks left: {len(asyncio.all_tasks()) - 1}")


def main() -> None:
    asyncio.run(show())


if __name__ == "__main__":
    main()
