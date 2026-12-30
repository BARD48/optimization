"""Three processes want to call one service, which allows a call every two seconds."""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from velopt.database.shared_spacing import baseline, claim_slot, create_slots


def main() -> None:
    timers = [baseline.LocalSpacing(clock=lambda: 100.0) for _ in range(3)]
    alone = [timer.claim_slot("mail", 2.0) for timer in timers for _ in range(2)]
    print("a timer in each process: calls at", sorted(slot.at for slot in alone if slot))

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "slots.db"
        with (
            closing(sqlite3.connect(path)) as one,
            closing(sqlite3.connect(path)) as two,
            closing(sqlite3.connect(path)) as three,
        ):
            create_slots(one)
            together = [
                claim_slot(process, "mail", 2.0, longest_wait=8, clock=lambda: 100.0)
                for process in (one, two, three) * 2
            ]
    print("one row for all of them: calls at", sorted(slot.at for slot in together if slot))
    print(f"refused, because the wait would be over 8 seconds: {together.count(None)}")


if __name__ == "__main__":
    main()
