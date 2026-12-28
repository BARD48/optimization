"""Two equal arms on a folder of files, in the usual way and with a fresh state."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.measurement.arm_state_reset import fresh_state
from velopt.measurement.arm_state_reset.baseline import run_back_to_back


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        folder, cache = Path(name) / "store", dict[str, int]()
        folder.mkdir()
        for number in range(8):
            (folder / f"{number}.txt").write_text("x" * 100)

        def arm() -> str:
            """Reads all files that are not cached, and leaves four more behind."""
            files = sorted(folder.iterdir())
            read = [file for file in files if file.name not in cache]
            cache.update((file.name, len(file.read_text())) for file in read)
            for number in range(4):
                (folder / f"{len(files) + number}.txt").write_text("y" * 100)
            return f"{len(files)} files, {len(read)} read"

        with fresh_state(folder, resets=[cache.clear]) as state:
            print("each arm starts from the same state:")
            for arm_name in "AB":
                digest = state.restore()
                print(f"  arm {arm_name}: {arm()} (start {digest[:8]})")
        print(f"afterwards the original is back: {len(list(folder.iterdir()))} files")

        print("one arm after the other:")
        for arm_name, seen in run_back_to_back({"A": arm, "B": arm}).items():
            print(f"  arm {arm_name}: {seen}")


if __name__ == "__main__":
    main()
