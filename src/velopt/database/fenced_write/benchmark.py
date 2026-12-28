"""Writes under a lock that is held, and writes by a job whose lock is gone."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import async_runner, scratch, unavailable


@dataclass(frozen=True)
class Outcome:
    rows: list[tuple[int, str]]
    late_writes: int


@dataclass
class State:
    items: int
    first_key: int
    runner: asyncio.Runner
    schema: Any
    writer: Any
    holder: Any
    stranger: Any


def _setup(items: int) -> State:
    schema = scratch()
    db = schema.__enter__()
    runner = async_runner()
    # Both variants are prepared at the same time, and advisory locks belong to the database.
    first_key = secrets.randbits(62)

    async def prepare() -> State:
        writer, holder, stranger = [await db.connect_async() for _ in range(3)]
        await writer.execute("CREATE TABLE item (id integer PRIMARY KEY, state text NOT NULL)")
        await writer.execute(
            "INSERT INTO item SELECT n, '' FROM generate_series(1, %s) n", (items,)
        )
        for number in range(1, items + 1):
            await holder.execute("SELECT pg_advisory_lock(%s::bigint)", (first_key + number,))
        return State(items, first_key, runner, schema, writer, holder, stranger)

    return runner.run(prepare())


def _teardown(state: State) -> None:
    async def close() -> None:
        for connection in (state.writer, state.holder, state.stranger):
            await connection.close()

    state.runner.run(close())
    state.runner.close()
    state.schema.__exit__(None, None, None)


def _variant(checked: bool) -> Callable[[State], Outcome]:
    async def work(state: State) -> Outcome:
        from velopt.database.fenced_write import baseline, optimized

        guard = optimized.fenced if checked else baseline.assumed
        writer, late = state.writer, 0
        await writer.execute("UPDATE item SET state = ''")
        for number in range(1, state.items + 1):
            async with guard(writer, state.first_key + number, state.holder.info.backend_pid):
                await writer.execute("UPDATE item SET state = 'done' WHERE id = %s", (number,))
        rows = await (await writer.execute("SELECT id, state FROM item ORDER BY id")).fetchall()
        try:
            # This session never had the lock, which looks the same as having lost it.
            async with guard(writer, state.first_key + 1, state.stranger.info.backend_pid):
                await writer.execute("UPDATE item SET state = 'late' WHERE id = 1")
                late += 1
        except optimized.LockLost:
            pass
        return Outcome(rows, late)

    return lambda state: state.runner.run(work(state))


SUITE = Suite(
    technique="database.fenced_write",
    variants=(
        Variant("lock assumed", _variant(False), _setup, _teardown, unavailable),
        Variant("lock checked", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={"small": lambda: 2, "medium": lambda: 15, "large": lambda: 60},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda outcome: {"late_writes": outcome.late_writes},
    time_is_secondary=True,
    notes="the check costs two statements a transaction; it is there to refuse the late write",
)
