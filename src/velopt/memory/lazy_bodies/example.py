"""List a folder of large files, read one, and notice that one was changed."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.memory._held import held_bytes
from velopt.memory.lazy_bodies import BodyChanged, LazyBodies
from velopt.memory.lazy_bodies.baseline import FullBodies


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for number in range(10):
            (folder / f"report-{number}.txt").write_bytes(bytes([65 + number]) * 200_000)
        full = FullBodies(folder, "*.txt")
        lazy = LazyBodies(folder, "*.txt", max_cached_bytes=500_000)
        print("same listing:", list(full) == list(lazy), f"with {len(lazy)} files")
        print(f"all bodies in memory: {held_bytes(full):>9,} bytes")
        print(f"index only:           {held_bytes(lazy):>9,} bytes")
        for number in range(10):
            lazy.read(f"report-{number}.txt")
        print(f"cached after reading all: {lazy.cached_bytes:,} bytes")
        (folder / "report-3.txt").write_text("a new version")
        try:
            lazy.read("report-3.txt")
        except BodyChanged as error:
            print("noticed:", error)


if __name__ == "__main__":
    main()
