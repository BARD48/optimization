"""Ask for room for a nightly backup, on a real disk and on a pretended full one."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from velopt.reliability.room_check import NotEnoughSpace, require_space


def main() -> None:
    gib = 1024**3
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "backups" / "2030-01-01" / "data.tar"
        room = require_space(target, last_size=2_000_000, floor=0)
        print(f"{room.needed:,} bytes needed for the backup")
        print(f"the folder does not exist yet: {not target.parent.exists()}")
        print(f"the right disk was asked: {room.free <= shutil.disk_usage(folder).total}")
        try:
            require_space(
                "data.tar",
                last_size=40 * gib,
                floor=10 * gib,
                usage=lambda path: SimpleNamespace(free=50 * gib),
            )
        except NotEnoughSpace as error:
            print(f"refused before the start: {error.strerror}")


if __name__ == "__main__":
    main()
