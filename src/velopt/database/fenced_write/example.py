"""A job loses its lock while it works. One way it writes anyway, the other way it is told."""

from __future__ import annotations

from velopt.database._postgres import Scratch, run_async, scratch, unavailable

KEY = 7_200_000_001


async def show(db: Scratch) -> None:
    from velopt.database.fenced_write import LockLost, baseline, fenced

    async with (
        await db.connect_async() as holder,
        await db.connect_async() as next_worker,
        await db.connect_async() as writer,
    ):
        await writer.execute("CREATE TABLE report (id integer PRIMARY KEY, author text)")
        await writer.execute("INSERT INTO report VALUES (1, 'nobody')")

        async def author() -> str:
            row = await (await writer.execute("SELECT author FROM report")).fetchone()
            return str(row[0]) if row else "?"

        await holder.execute("SELECT pg_advisory_lock(%s::bigint)", (KEY,))
        pid = holder.info.backend_pid
        async with fenced(writer, KEY, pid):
            await writer.execute("UPDATE report SET author = 'first'")
        print(f"lock held:              the report is by {await author()}")

        await next_worker.execute("SELECT pg_terminate_backend(%s, 5000)", (pid,))
        await next_worker.execute("SELECT pg_advisory_lock(%s::bigint)", (KEY,))
        async with fenced(writer, KEY, next_worker.info.backend_pid):
            await writer.execute("UPDATE report SET author = 'second'")
        print(f"another job took over:  the report is by {await author()}")

        try:
            async with fenced(writer, KEY, pid):
                await writer.execute("UPDATE report SET author = 'first, too late'")
        except LockLost as error:
            print(f"checked late write:     LockLost: {error}")
        print(f"                        the report is by {await author()}")
        async with baseline.assumed(writer, KEY, pid):
            await writer.execute("UPDATE report SET author = 'first, too late'")
        print(f"unchecked late write:   the report is by {await author()}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        run_async(show(db))


if __name__ == "__main__":
    main()
