"""A replay that is interrupted three times and still finishes, block by block."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.bounded_replay import FileCheckpoint, replay


def main() -> None:
    log = [(number, f"event {number}") for number in range(1, 1001)]
    applied: list[str] = []
    crash_after = iter((250, 480, 900))
    crash_at = next(crash_after)

    def read(after: int, limit: int) -> list[tuple[int, str]]:
        return log[after : after + limit]

    def apply(entries: list[str]) -> None:
        for entry in entries:
            if len(applied) == crash_at:
                raise RuntimeError("killed")
            applied.append(entry)

    with tempfile.TemporaryDirectory() as folder:
        checkpoint = FileCheckpoint(Path(folder) / "position")
        while True:
            begin = checkpoint.load()
            try:
                report = replay(read, apply, checkpoint, block_size=100)
            except RuntimeError:
                print(f"started after {begin:>4}: killed, checkpoint at {checkpoint.load()}")
                crash_at = next(crash_after, -1)
                continue
            print(f"started after {begin:>4}: finished at {report.position}")
            break
    print(f"{len(set(applied))} different events applied, {len(applied) - 1000} of them twice")


if __name__ == "__main__":
    main()
