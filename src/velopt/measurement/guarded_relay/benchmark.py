"""A client that runs away against a counted service, directly and through the relay."""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.guarded_relay import baseline, optimized

MARK = b"synthetic:"
PATH = "/v1/answer"
BUDGET = 40


@dataclass(frozen=True)
class Traffic:
    requests: tuple[optimized.RelayRequest, ...]


def make_traffic(honest: int, repeats: int) -> Traffic:
    """``honest`` different marked requests; then, for every one, ``repeats`` more of the same and
    one with a record that carries no mark.
    """
    marked = [
        optimized.RelayRequest("POST", PATH, body=MARK + b" case %d" % n) for n in range(honest)
    ]
    loop = []
    for number in range(honest * repeats):
        loop.append(marked[number % honest])
        if number % repeats == 0:
            loop.append(optimized.RelayRequest("POST", PATH, body=b"record %d" % number))
    return Traffic((*marked, *loop))


@dataclass(frozen=True)
class Outcome:
    honest: tuple[bytes, ...]  # the first answer to each marked request
    reached: int
    unmarked_left: int
    calls_in_replay: int


async def _run(traffic: Traffic, *, guarded: bool) -> Outcome:
    received: list[bytes] = []

    async def service(request: optimized.RelayRequest) -> optimized.RelayReply:
        received.append(request.body)
        return optimized.RelayReply(200, b"echo " + request.body)

    async def send_all(handle: optimized.Forward) -> dict[bytes, bytes]:
        first: dict[bytes, bytes] = {}
        for request in traffic.requests:
            reply = await handle(request)
            if request.body.startswith(MARK):
                first.setdefault(request.body, reply.body)
        return first

    with tempfile.TemporaryDirectory() as folder:
        if guarded:
            relay = optimized.GuardedRelay(
                service,
                store=Path(folder),
                allowed=[("POST", PATH)],
                is_synthetic=lambda request: request.body.startswith(MARK),
                budget=BUDGET,
            )
            answers = await send_all(relay.handle)
        else:
            answers = await send_all(lambda request: baseline.call_directly(service, request))
        reached = len(received)
        unmarked = sum(not body.startswith(MARK) for body in received)
        # The second version of the system: with recordings it needs no service.
        if guarded:
            await send_all(optimized.Replay(folder).handle)
        else:
            await send_all(lambda request: baseline.call_directly(service, request))
    return Outcome(tuple(answers.values()), reached, unmarked, len(received) - reached)


def same_answers(direct: Outcome, relayed: Outcome) -> bool:
    return direct.honest == relayed.honest and relayed.reached <= direct.reached


def _facts(outcome: Outcome) -> Mapping[str, float]:
    return {
        "calls_reached_service": outcome.reached,
        "unmarked_requests_left": outcome.unmarked_left,
        "calls_in_second_run": outcome.calls_in_replay,
    }


SUITE = Suite(
    technique="measurement.guarded_relay",
    variants=(
        Variant("direct", lambda traffic: asyncio.run(_run(traffic, guarded=False))),
        Variant("guarded relay", lambda traffic: asyncio.run(_run(traffic, guarded=True))),
    ),
    datasets={
        "small": lambda: Traffic(make_traffic(8, 1).requests[:8]),  # honest and short
        "medium": lambda: make_traffic(10, 20),
        "large": lambda: make_traffic(10, 200),
    },
    equivalent=same_answers,
    observe=_facts,
    time_is_secondary=True,
    notes="small is an honest short run: the relay saves nothing in the first run and only costs",
)
