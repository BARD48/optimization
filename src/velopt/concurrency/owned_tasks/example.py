"""A request starts three background jobs: one works, one fails, one never ends."""

from __future__ import annotations

import asyncio

from velopt.concurrency.owned_tasks import OwnerClosed, TaskOwner


async def send_mail(log: list[str]) -> None:
    await asyncio.sleep(0.01)
    log.append("mail sent")


async def update_index() -> None:
    raise ConnectionError("index is away")


async def heartbeat(log: list[str]) -> None:
    try:
        while True:
            await asyncio.sleep(0.01)
    finally:
        log.append("heartbeat stopped cleanly")


async def demonstrate() -> None:
    log: list[str] = []
    owner = TaskOwner(on_error=lambda task, error: log.append(f"{task.get_name()}: {error!r}"))
    async with owner:
        owner.start(send_mail(log), name="mail")
        owner.start(update_index(), name="index")
        owner.start(heartbeat(log), name="heartbeat")
        await asyncio.sleep(0.05)
        print(f"running after a while: {len(owner)}")
    print(*log, sep="\n")
    print(f"running after the owner closed: {len(owner)}")
    try:
        owner.start(send_mail(log))
    except OwnerClosed as error:
        print(f"one more job: refused, {error}")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
