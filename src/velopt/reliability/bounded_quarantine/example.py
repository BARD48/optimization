"""Outputs fail one after the other; the folder keeps the latest and stays within its limits."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from velopt.reliability.bounded_quarantine import Quarantine


def main() -> None:
    now = [time.time()]  # a clock that this example moves by hand
    with tempfile.TemporaryDirectory() as root:
        work = Path(root) / "work"
        work.mkdir()
        quarantine = Quarantine(
            Path(root) / "failed", max_files=3, max_bytes=250, max_age=3600, clock=lambda: now[0]
        )

        def show(event: str) -> None:
            names = [path.name.split("-", 2)[2] for path in quarantine.kept()]
            total = sum(path.stat().st_size for path in quarantine.kept())
            print(f"{event:<32} {len(names)} files, {total:>3} bytes: {' '.join(names)}")

        for number, size in enumerate((40, 50, 60, 70, 200, 300)):
            output = work / f"report-{number}.txt"
            output.write_bytes(b"x" * size)
            place = quarantine.keep(output)
            show(f"report-{number} failed, {size} bytes")
            if place is None:
                print("  it does not fit at all and stays where it is")
            now[0] += 60
        now[0] += 3600
        print(f"an hour later: {quarantine.prune()} deleted, {len(quarantine.kept())} left")


if __name__ == "__main__":
    main()
