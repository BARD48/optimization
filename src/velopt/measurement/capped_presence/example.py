"""An hour of visitors, asked for the active ones at a few moments."""

from __future__ import annotations

import random

from velopt.measurement.capped_presence import PresenceCounter
from velopt.measurement.capped_presence.baseline import PresenceSet


def main() -> None:
    now, pick = [0.0], random.Random(2)

    def clock() -> float:
        return now[0]

    usual = PresenceSet(window=300, clock=clock)
    counter = PresenceCounter(window=300, cap=1_000, clock=clock)
    print("minute  users seen in the last...   names kept by the usual way")
    for minute in range(1, 61):
        crowd = 3_000 if 40 <= minute < 45 else 60
        for _ in range(crowd):
            now[0] += 60 / crowd
            name = f"user {pick.randrange(100_000 if crowd > 60 else 400)}"
            usual.seen(name)
            counter.seen(name)
        if minute % 12 == 0 or minute == 44:
            presence = counter.presence()
            print(
                f"{minute:>6}  {presence.covers:>4.0f} s: {presence!s:<14}"
                f"      {len(usual.last_seen):>8,}"
            )
    now[0] += 3600
    print(f"an hour later: {counter.presence()} active, {len(usual.last_seen):,} names kept")


if __name__ == "__main__":
    main()
