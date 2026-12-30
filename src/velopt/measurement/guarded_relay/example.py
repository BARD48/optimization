"""A client that loops, one that sends a real-looking record, and a replay afterwards."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from velopt.measurement.guarded_relay import GuardedRelay, RelayReply, RelayRequest, Replay

MARK = b"synthetic-test-data"


async def service(request: RelayRequest) -> RelayReply:
    return RelayReply(200, b"answer to " + request.body)


async def run(store: Path) -> None:
    relay = GuardedRelay(
        service,
        store=store,
        allowed=[("POST", "/v1/summarise")],
        is_synthetic=lambda request: request.body.startswith(MARK),
        budget=3,
    )

    async def ask(body: bytes) -> None:
        reply = await relay.handle(RelayRequest("POST", "/v1/summarise", body=body))
        print(f"  {reply.source}: {reply.reason or reply.body.decode()}")

    await ask(b"a letter from a customer")
    for _ in range(5):
        await ask(MARK + b" case 1")
    print("calls used:", relay.calls_used)
    replay = Replay(store)
    again = await replay.handle(RelayRequest("POST", "/v1/summarise", body=MARK + b" case 1"))
    print(f"replayed without the service: {again.source}, {again.body.decode()}")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(run(Path(folder)))


if __name__ == "__main__":
    main()
