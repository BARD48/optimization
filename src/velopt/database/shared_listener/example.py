"""Three workers of one process wait for changes, and share one listening connection."""

from __future__ import annotations

import asyncio

from velopt.database._postgres import Scratch, run_async, scratch, unavailable


async def show(db: Scratch) -> None:
    from velopt.database.shared_listener import NotificationHub, Subscription, signal

    channel = db.name  # this example's own, on a server that others may use

    async def worker(name: str, subscription: Subscription) -> None:
        async for reason in subscription:
            async with await db.connect_async() as connection:
                row = await (await connection.execute("SELECT n FROM setting")).fetchone()
            print(f"  {name}: looked because of '{reason}', n is {row[0] if row else None}")
            if row and row[0] == 3:
                return

    async with (
        await db.connect_async() as writer,
        NotificationHub(db.connect_async, channel=channel) as hub,
    ):
        await writer.execute("CREATE TABLE setting (n integer); INSERT INTO setting VALUES (0)")
        async with (
            hub.subscribe("setting") as one,
            hub.subscribe("setting") as two,
            hub.subscribe("setting") as three,
        ):
            while not hub.listening:
                await asyncio.sleep(0.01)
            print(f"connections of the hub for 3 subscribers: {db.sessions() - 1}")
            async with writer.transaction():
                for _ in range(3):
                    await writer.execute("UPDATE setting SET n = n + 1")
                    await writer.execute(*signal("setting", channel))
            await asyncio.gather(worker("a", one), worker("b", two), worker("c", three))


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        run_async(show(db))


if __name__ == "__main__":
    main()
