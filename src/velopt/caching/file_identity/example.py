"""Read a file three times, replace it, and delete it."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from velopt.caching.file_identity import cached_by_file


def main() -> None:
    parsed: list[str] = []

    def parse(path: str) -> dict[str, int]:
        parsed.append(path)
        return json.loads(Path(path).read_text(encoding="utf-8"))

    load = cached_by_file(parse)
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder, "config.json")
        config.write_text('{"limit": 1}', encoding="utf-8")
        for _ in range(3):
            load(config)
        print(f"three reads: {load(config)}, parsed {len(parsed)} time")

        times = config.stat()
        beside = Path(folder, "config.new")
        beside.write_text('{"limit": 2}', encoding="utf-8")
        os.utime(beside, ns=(times.st_atime_ns, times.st_mtime_ns))
        os.replace(beside, config)
        print("replaced by a file of the same size and the same time")
        print(f"next read:   {load(config)}, parsed {len(parsed)} times")

        config.unlink()
        try:
            load(config)
        except FileNotFoundError:
            print("deleted: the next read says so")


if __name__ == "__main__":
    main()
