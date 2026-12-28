"""A slow report is accepted at once, and the result arrives signed, on the second attempt."""

from __future__ import annotations

import json
import tempfile
from collections.abc import Mapping
from pathlib import Path

from velopt.reliability.accept_then_deliver import AcceptDesk, allow_list, verify_delivery

SECRET = b"an example secret, not for real use"


def main() -> None:
    now = [1_000_000.0]
    statuses = [503, 200]

    def receiver(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
        call = verify_delivery(SECRET, headers, body, clock=lambda: now[0])
        status = statuses.pop(0)
        print(f"  delivery of {call[:8]}... answered {status}: {json.loads(body)['result']}")
        return status

    with (
        tempfile.TemporaryDirectory() as folder,
        AcceptDesk(
            Path(folder) / "desk.db",
            secret=SECRET,
            allowed=allow_list(["https://client.example"]),
            send=receiver,
            clock=lambda: now[0],
        ) as desk,
    ):
        first = desk.accept("acme", "report-7", {"pages": 3}, "https://client.example/done")
        again = desk.accept("acme", "report-7", {"pages": 3}, "https://client.example/done")
        print(f"accepted; a repeat gets the same id: {first.call_id == again.call_id}")
        desk.work_one(lambda payload: f"{payload['pages']} pages rendered")
        now[0] += 60
        desk.deliver_due()
        print(f"state: {desk.fetch('acme', first.call_id).delivery}")


if __name__ == "__main__":
    main()
