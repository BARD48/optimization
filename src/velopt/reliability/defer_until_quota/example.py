"""One owner has no allowance left, another has; only the second one's work is prepared."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import partial

from velopt.reliability.defer_until_quota import Deferred, QuotaDeferral


def _prepare_and_send(owner: str) -> str:
    return f"prepared and sent for {owner}"


def main() -> None:
    left = {"acme": 0, "globex": 5}
    now = datetime(2030, 3, 14, 15, 0, tzinfo=UTC).timestamp()
    gate = QuotaDeferral(left.get, tz=UTC, period="day", spread=600, clock=lambda: now)
    for owner in ("acme", "globex"):
        outcome = gate.run(owner, partial(_prepare_and_send, owner))
        if isinstance(outcome, Deferred):
            when = datetime.fromtimestamp(outcome.until, UTC)
            print(f"{owner}: {outcome.reason}; runs again {when:%Y-%m-%d %H:%M:%S} UTC")
        else:
            print(f"{owner}: {outcome}")


if __name__ == "__main__":
    main()
