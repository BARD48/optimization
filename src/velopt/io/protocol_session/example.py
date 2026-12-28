"""A service that wants a sign-in before the first question, asked by two people."""

from __future__ import annotations

import asyncio
from itertools import count

from velopt.io.protocol_session import SessionKeeper, SessionUnknown

log: list[str] = []
known: dict[str, str] = {}
numbers = count(1)


async def sign_in(endpoint: str, identity: str) -> str:
    await asyncio.sleep(0.01)
    session = f"session {next(numbers)}"
    known[session] = identity
    log.append(f"sign-in of {identity}")
    return session


async def sign_out(session: str) -> None:
    await asyncio.sleep(0.01)
    log.append(f"sign-out of {known.pop(session, 'somebody forgotten')}")


async def who_am_i(session: str) -> str:
    await asyncio.sleep(0.01)
    if session not in known:
        log.append("unknown session")
        raise SessionUnknown(session)
    return known[session]


async def run() -> None:
    async with SessionKeeper(sign_in, sign_out, max_sessions=10) as keeper:
        people = ["ann", "bob"] * 5
        answers = await asyncio.gather(*(keeper.call("shop", who, who_am_i) for who in people))
        print(f"{len(answers)} calls, all answered for the right person: {answers == people}")
        print(f"  {log}")

        known.clear()  # the service starts again and has forgotten everybody
        log.clear()
        answers = await asyncio.gather(*(keeper.call("shop", "ann", who_am_i) for _ in range(3)))
        print(f"after a restart of the service: {answers}")
        print(f"  {log}")
        log.clear()
    print(f"at the end: {sorted(log)}")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
