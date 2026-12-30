"""Users who call a stateful service now and then, in simulated time.

Every message takes one round trip. Agreeing on a session takes two, ending it takes one. The
server forgets a session that was not used for a minute.
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import NamedTuple, Protocol

from velopt.bench import Suite, Variant
from velopt.bench.virtual_time import run_virtual
from velopt.io.protocol_session.baseline import call_once
from velopt.io.protocol_session.optimized import SessionKeeper, SessionUnknown

ROUND_TRIP = 0.04
FORGOTTEN_AFTER = 60.0


class Step(NamedTuple):
    pause: float
    questions: int  #: asked side by side


@dataclass
class Server:
    owners: dict[int, str] = field(default_factory=dict)
    used: dict[int, float] = field(default_factory=dict)
    handshakes: int = 0
    refusals: int = 0
    most_open: int = 0

    async def open(self, endpoint: str, identity: str) -> int:
        await asyncio.sleep(2 * ROUND_TRIP)
        now = asyncio.get_running_loop().time()
        self.owners = {
            session: owner
            for session, owner in self.owners.items()
            if now - self.used[session] < FORGOTTEN_AFTER
        }
        self.handshakes += 1
        self.owners[self.handshakes] = f"{identity} at {endpoint}"
        self.used[self.handshakes] = now
        self.most_open = max(self.most_open, len(self.owners))
        return self.handshakes

    async def close(self, session: int) -> None:
        await asyncio.sleep(ROUND_TRIP)
        self.owners.pop(session, None)

    async def ask(self, question: str, session: int) -> str:
        await asyncio.sleep(ROUND_TRIP)
        now = asyncio.get_running_loop().time()
        if session not in self.owners or now - self.used[session] >= FORGOTTEN_AFTER:
            self.owners.pop(session, None)
            self.refusals += 1
            raise SessionUnknown(session)
        self.used[session] = now
        return f"{question} for {self.owners[session]}"


class Outcome(NamedTuple):
    answers: list[list[str]]  #: of each user, in the order of the questions
    waited: list[float]
    server: Server


class Caller(Protocol):
    def __call__(
        self, endpoint: str, identity: str, request: Callable[[int], Awaitable[str]]
    ) -> Awaitable[str]: ...


def make(users: int, steps: int) -> list[list[Step]]:
    """Each user asks one to three questions, reads for a while, and sometimes goes away."""
    pick = random.Random(users)
    return [
        [
            Step(pick.uniform(100, 200) if pick.random() < 0.1 else pick.uniform(1, 20), n)
            for n in pick.choices((1, 2, 3), k=steps)
        ]
        for _ in range(users)
    ]


async def _use(call: Caller, server: Server, plan: list[list[Step]]) -> Outcome:
    clock = asyncio.get_running_loop().time
    waited: list[float] = []

    async def ask(user: int, question: str) -> str:
        begin = clock()
        answer = await call("service", f"user {user}", partial(server.ask, question))
        waited.append(clock() - begin)
        return answer

    async def be(user: int, steps: list[Step]) -> list[str]:
        answers: list[str] = []
        for number, step in enumerate(steps):
            await asyncio.sleep(step.pause)
            questions = [f"question {number}.{n}" for n in range(step.questions)]
            answers += await asyncio.gather(*(ask(user, question) for question in questions))
        return answers

    answers = await asyncio.gather(*(be(user, steps) for user, steps in enumerate(plan)))
    return Outcome(list(answers), waited, server)


async def _each_alone(plan: list[list[Step]]) -> Outcome:
    server = Server()
    return await _use(partial(call_once, server.open, server.close), server, plan)


async def _kept(plan: list[list[Step]]) -> Outcome:
    """With room for three quarters of the users."""
    server = Server()
    room = max(1, len(plan) * 3 // 4)
    async with SessionKeeper(server.open, server.close, max_sessions=room) as keeper:
        return await _use(keeper.call, server, plan)


def _observe(outcome: Outcome) -> dict[str, float]:
    return {
        "handshakes": outcome.server.handshakes,
        "refused_then_repeated": outcome.server.refusals,
        "most_sessions_open": outcome.server.most_open,
        "mean_wait_ms": round(1000 * sum(outcome.waited) / len(outcome.waited), 1),
    }


SUITE = Suite(
    technique="io.protocol_session",
    variants=(
        Variant("a session per call", lambda plan: run_virtual(_each_alone(plan), strict=True)),
        Variant("kept sessions", lambda plan: run_virtual(_kept(plan), strict=True)),
    ),
    datasets={
        "small": lambda: make(8, 6),
        "medium": lambda: make(40, 20),
        "large": lambda: make(70, 35),
    },
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=_observe,
    time_is_secondary=True,
    notes="the network is simulated, so the time is that of the program alone",
)
