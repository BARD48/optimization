"""An SQLite connection refuses other threads. Give it one of its own, and use it from many."""

from __future__ import annotations

import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor

from velopt.concurrency.dedicated_thread import OwnerThread


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")  # usable only in the thread that made it
    connection.execute("CREATE TABLE notes (text TEXT)")
    return connection


async def async_users(owner: OwnerThread, connection: sqlite3.Connection) -> int:
    def count() -> int:
        return connection.execute("SELECT count(*) FROM notes").fetchone()[0]

    return (await asyncio.gather(*(owner.call_async(count) for _ in range(5))))[0]


def main() -> None:
    with OwnerThread() as owner, owner.opened(connect, sqlite3.Connection.close) as connection:
        try:
            connection.execute("SELECT 1")
        except sqlite3.ProgrammingError:
            print("called directly: refused, this is not the thread that opened it")

        def write(number: int) -> None:
            owner.call(connection.execute, "INSERT INTO notes VALUES (?)", (f"note {number}",))

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(write, range(200)))
        print(
            f"written by 8 threads, read by 5 tasks: {asyncio.run(async_users(owner, connection))}"
        )
    print("connection and thread are closed")


if __name__ == "__main__":
    main()
