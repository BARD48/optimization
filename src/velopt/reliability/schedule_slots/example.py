"""Two processes, one hourly job, and a night when both were off."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.schedule_slots import SlotClaimer


def main() -> None:
    now = 0.0

    def clock(hours: float) -> str:
        return f"{int(hours):02}:{round(hours % 1 * 60):02}"

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "slots.db"
        processes = {name: SlotClaimer(path, clock=lambda: now) for name in ("A", "B")}
        #   time of asking, how long the run takes, both in hours
        for hours, takes in (
            (1.01, 0.2),
            (1.5, 0.2),
            (2.02, 1.5),
            (3.6, 0),
            (4.0, 0.1),
            (9.7, 0.1),
        ):
            for name, process in processes.items():
                now = hours * 3600
                claim = process.claim("report", 3600)
                if claim is None:
                    print(f"{clock(hours)} {name}: nothing to do")
                    continue
                missed = f", {claim.missed} missed before it" if claim.missed else ""
                print(f"{clock(hours)} {name}: runs the slot of {clock(claim.slot / 3600)}{missed}")
                now += takes * 3600
                process.finish(claim)
                print(f"{clock(now / 3600)} {name}: done")


if __name__ == "__main__":
    main()
