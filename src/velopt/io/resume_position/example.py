"""Follow a log through a restart, a crash and a rotation."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.io.resume_position import PositionedReader


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        log, state = Path(folder) / "app.log", Path(folder) / "reader.json"

        def show(event: str, *, commit: bool = True) -> None:
            reader = PositionedReader(log, state)  # a new process each time
            while lines := reader.read():
                print(f"{event:28} {[line.decode() for line in lines]}")
                if not commit:
                    return
                reader.commit()

        log.write_bytes(b"one\ntwo\nthr")
        show("first start")
        with open(log, "ab") as file:
            file.write(b"ee\nfour\n")
        show("crash before the commit", commit=False)
        show("started again")
        with open(log, "ab") as file:
            file.write(b"five\n")
        log.rename(log.with_name("app.log.1"))
        log.write_bytes(b"six\n")
        show("after a rotation")


if __name__ == "__main__":
    main()
