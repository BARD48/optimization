"""Five jobs with a lock each, on one connection, and what happens when it is cut."""

from __future__ import annotations

import asyncio

from velopt.database._postgres import Scratch, run_async, scratch, unavailable


async def show(db: Scratch) -> None:
    from velopt.database.lock_session import LockSession, SessionLost

    async with LockSession(db.connect_async) as locks, await db.connect_async() as other:
        everybody = asyncio.Barrier(6)

        async def job(key: int) -> None:
            async with locks.hold(key):
                await everybody.wait()  # all five hold their lock now
                await everybody.wait()

        jobs = [asyncio.create_task(job(key)) for key in range(1, 6)]
        await everybody.wait()
        cursor = await other.execute(
            "SELECT count(*), count(DISTINCT pid) FROM pg_locks"
            " WHERE locktype = 'advisory' AND pid IN"
            " (SELECT pid FROM pg_stat_activity WHERE application_name = %s)",
            (db.name,),
        )
        held, sessions = await cursor.fetchone() or (0, 0)
        print(f"jobs running: {len(jobs)}, locks held: {held}, connections used: {sessions}")
        await everybody.wait()
        await asyncio.gather(*jobs)

        try:
            async with locks.hold(1) as lock:
                await other.execute("SELECT pg_terminate_backend(%s, 5000)", (lock.session_pid,))
                await locks.check()
        except SessionLost as error:
            print(f"the session was cut: lost = {lock.lost} ({type(error).__name__})")
        async with locks.hold(1) as lock:
            print(f"locked again on a new session: lost = {lock.lost}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        run_async(show(db))


if __name__ == "__main__":
    main()
