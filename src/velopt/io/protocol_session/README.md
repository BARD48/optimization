# Kept protocol sessions

`io.protocol_session`

## Problem

A protocol starts with an exchange about version, abilities and identity, and every later request
names the session that came out of it. A client that begins anew for each call pays for the exchange
each time, and each session it does not end stays on the server until it is forgotten there.

## When to use it

- The service has sessions, and a client calls it more than once.
- The answer of the server tells "I do not know this session" from other errors.
- Session data is small: an identifier and what was agreed on.

## Approach

Keep the session for each pair of endpoint and identity. Use it until the server says that it does
not know it. Only then begin again, once, and repeat the call: the server has not done anything with
it yet.

## Baseline implementation

[baseline.py](baseline.py) opens a session, sends the request and closes the session.

## Optimized implementation

[optimized.py](optimized.py):

- The key is endpoint **and** identity. Two people never share a session, even if they ask the same
  service at the same moment.
- The exchange runs in a task of its own. Calls that come meanwhile wait for the same task, and a
  caller that gives up does not cancel it for the others. If it fails, all who wait get the error
  and nothing is kept.
- When a request raises `SessionUnknown`, its session is dropped. If another call has already put a
  new one in its place, that one is used. The request is repeated once. All other errors pass
  through without a repetition, because the request may have had an effect.
- The number of sessions is limited. A new one takes the place of the idle session whose last call
  began longest ago; the old one is closed before the new one is opened. If all are in use, the call
  waits for a place.

## Usage

```python
import asyncio

from velopt.io import SessionKeeper, SessionUnknown

server = {}  # what the server knows


async def sign_in(endpoint, identity):
    session = f"session {len(server) + 1}"
    server[session] = identity
    return session


async def sign_out(session):
    server.pop(session, None)


async def ask(session):
    if session not in server:  # with HTTP this would be a certain status
        raise SessionUnknown(session)
    return f"{server[session]} in {session}"


async def main():
    async with SessionKeeper(sign_in, sign_out, max_sessions=50) as keeper:
        first = await asyncio.gather(*(keeper.call("shop", "ann", ask) for _ in range(5)))
        assert first == ["ann in session 1"] * 5
        assert await keeper.call("shop", "bob", ask) == "bob in session 2"
        del server["session 1"]  # the server forgets
        server["session 7"] = "somebody else"
        assert await keeper.call("shop", "ann", ask) == "ann in session 3"
    assert list(server) == ["session 7"]


asyncio.run(main())
```

## Benchmark

```bash
velopt bench io.protocol_session --quick
```

Users with pauses of different length talk to a simulated server that forgets idle sessions, and the
keeper has room for three quarters of them. All answers must be equal, and each says for whom it was
given. `handshakes` and `mean_wait_ms` are the point. The waiting is simulated, so the time in the
table is only the work of the program itself.

## Time complexity

O(1) for a call whose session exists. For a new one with a full keeper, O(s) to pass over the
sessions in use, and a waiting call looks again whenever a session becomes idle.

## Space complexity

O(s) for at most `max_sessions` sessions, here and on the server.

## Trade-offs

- After a long pause the first call may be refused, and costs one round trip more than a new session
  would have. If most pauses are longer than the server keeps a session, little is gained.
- If each identity calls only once, nothing is gained.
- With several servers behind one address that do not share sessions, calls are refused all the
  time. Send a session to the same server, or do without sessions.

## Limitations

- `request` must raise `SessionUnknown` only if the server has not touched the request. Raised for
  an uncertain case, it makes the request run twice.
- `SessionNotKept` is raised if the second session is refused as well.
- A session that the server has forgotten is dropped without a call of `close`. Keep connections in
  a client that all sessions use, not in the session.
- An error in `close` is logged and does not hinder the call that needed the place.
- There is no time limit inside. Give `open`, `close` and `request` their own; an `open` that hangs
  holds up all calls of its key, and `aclose` waits for the running calls.
- A request that calls the same keeper can wait for ever if all places are in use. A key that is in
  use without a break is never closed, so with too few places others may wait long.
- `open` and `close` see the context variables of whichever call needed them. They should use their
  arguments only.
- `identity` is held in memory as a key: use a name, not a password.
- For one event loop. It is not safe to call it from several threads.

## Tests

`tests/io/protocol_session` runs in simulated time and covers concurrent first calls, cancelled
callers, failed exchanges, forgotten sessions with many calls under way, errors that must not be
repeated, the limit under random load, waiting for a place, closing, and equal answers for every
identity. It fails if a task is left over or an error was not looked at.
