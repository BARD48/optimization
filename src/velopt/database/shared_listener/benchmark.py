"""Many subscribers follow a counter that is raised in a burst of transactions."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import Scratch, async_runner, scratch, unavailable

BURST = 10


@dataclass(frozen=True)
class Outcome:
    seen: list[int]
    connections: int
    wake_ups: int


@dataclass
class State:
    runner: asyncio.Runner
    schema: Any
    db: Scratch
    stack: AsyncExitStack = field(default_factory=AsyncExitStack)
    subscriptions: list[Any] = field(default_factory=list)
    writer: Any = None
    reader: Any = None
    connections: int = 0
    signal: Any = None


def _prepare(shared: bool) -> Callable[[int], State]:
    def setup(subscribers: int) -> State:
        schema = scratch()
        db: Scratch = schema.__enter__()
        state = State(async_runner(), schema, db)

        async def open_all() -> None:
            from velopt.database.shared_listener import baseline, optimized

            enter = state.stack.enter_async_context
            topic = db.name  # both variants are open at once, on one server
            state.signal = optimized.signal(topic)
            state.writer = await enter(await db.connect_async())
            state.reader = await enter(await db.connect_async())
            await state.writer.execute(
                "CREATE TABLE counter (n integer); INSERT INTO counter VALUES (0)"
            )
            if shared:
                hub = await enter(optimized.NotificationHub(db.connect_async))
                for _ in range(subscribers):
                    state.subscriptions.append(await enter(hub.subscribe(topic)))
                while not hub.listening:
                    await asyncio.sleep(0.005)
            else:
                for _ in range(subscribers):
                    state.subscriptions.append(
                        await enter(baseline.listen(db.connect_async, topic))
                    )
            state.connections = db.sessions() - 2

        state.runner.run(open_all())
        return state

    return setup


def _teardown(state: State) -> None:
    state.runner.run(state.stack.aclose())
    state.runner.close()
    state.schema.__exit__(None, None, None)


def _run(state: State) -> Outcome:
    wake_ups = 0

    async def value() -> int:
        row = await (await state.reader.execute("SELECT n FROM counter")).fetchone()
        return int(row[0])

    async def follow(subscription: Any, target: int) -> int:
        nonlocal wake_ups
        while (seen := await value()) < target:
            await subscription.wait()
            wake_ups += 1
        return seen

    async def everybody() -> list[int]:
        start = await value()
        followers = [
            asyncio.ensure_future(follow(subscription, start + BURST))
            for subscription in state.subscriptions
        ]
        for _ in range(BURST):
            async with state.writer.transaction():
                await state.writer.execute("UPDATE counter SET n = n + 1")
                await state.writer.execute(*state.signal)
        return [seen - start for seen in await asyncio.gather(*followers)]

    seen = state.runner.run(everybody())
    return Outcome(seen, state.connections, wake_ups)


SUITE = Suite(
    technique="database.shared_listener",
    variants=(
        Variant("listener each", _run, _prepare(False), _teardown, unavailable),
        Variant("one hub", _run, _prepare(True), _teardown, unavailable),
    ),
    datasets={"small": lambda: 4, "medium": lambda: 12, "large": lambda: 30},
    equivalent=lambda a, b: a.seen == b.seen,
    observe=lambda outcome: {
        "connections": outcome.connections,
        "wake_ups": outcome.wake_ups,
    },
    time_is_secondary=True,
    notes=f"a burst of {BURST} commits, each with a signal; everybody must see the last value",
)
