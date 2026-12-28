"""The same members written one by one and side by side."""

from __future__ import annotations

import tempfile
import time
import zipfile
from pathlib import Path

from velopt.bench.data import text
from velopt.io.parallel_members import baseline, write_archive


def main() -> None:
    page = text(12_000).encode()
    members = [(f"chapter {n}/text.txt", page[n * 1000 :] + page) for n in range(8)]
    with tempfile.TemporaryDirectory() as folder:
        for name, write in (
            ("one by one", baseline.write_archive),
            ("side by side", write_archive),
        ):
            target = Path(folder, "book.zip")
            start = time.perf_counter()
            write(target, members)
            taken = time.perf_counter() - start
            with zipfile.ZipFile(target) as archive:
                names = archive.namelist()
                sound = archive.testzip() is None
            print(f"{name:12} {taken * 1000:6.0f} ms, {target.stat().st_size:,} bytes", end="")
            print(f", {len(names)} members, in order: {names == sorted(names)}, sound: {sound}")
        print("left in the folder:", [path.name for path in Path(folder).iterdir()])


if __name__ == "__main__":
    main()
