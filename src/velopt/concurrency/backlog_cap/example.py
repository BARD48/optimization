"""The third report is told at once that two are waiting already."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.concurrency.backlog_cap import BacklogCap


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        queue = BacklogCap(Path(folder) / "q.db", per_class={"report": 2, "mail": 5}, total=6)
        for number in range(1, 4):
            offer = queue.offer("report", f"report {number}")
            word = "queued" if offer.accepted else f"refused ({offer.refused_by} full)"
            print(f"report {number}: {word}, {offer.ahead} ahead")
        print(f"taken: {queue.take().payload}")  # type: ignore[union-attr]
        print(f"room again: {queue.offer('report', 'report 3').accepted}")
        queue.close()


if __name__ == "__main__":
    main()
