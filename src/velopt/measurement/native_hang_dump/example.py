"""A regular expression that backtracks keeps the lock. Who sees which function it was?"""

from __future__ import annotations

import asyncio
import re
import tempfile
import time
from pathlib import Path

from velopt.measurement.native_hang_dump import HangDump, baseline


def match_that_backtracks(letters: int) -> None:
    re.match(r"(a+)+$", "a" * letters + "b")


def letters_for(seconds: float) -> int:
    """Each letter doubles the time."""
    letters = 14
    while letters < 30:
        start = time.perf_counter()
        match_that_backtracks(letters)
        if time.perf_counter() - start >= seconds / 2:
            return letters + 1
        letters += 1
    return letters


async def serve(path: Path, letters: int) -> None:
    async with (
        baseline.WatcherThread(timeout=0.1, interval=0.01) as watcher,
        HangDump(path, timeout=0.1, interval=0.02) as dump,
    ):
        await asyncio.sleep(0.05)
        start = time.perf_counter()
        match_that_backtracks(letters)
        held = time.perf_counter() - start
        await asyncio.sleep(0.05)
    text = path.read_text(errors="replace")  # noqa: ASYNC240  a few lines of a local file
    looks = [at - start for at, names in watcher.seen if "match_that_backtracks" in names]
    when = f"first after {looks[0]:.2f} s" if looks else "never"
    print(f"the call held the lock for {held:.2f} s")
    print(f"the watcher thread looked at it {len(looks)} times, {when}")
    print(f"the native dump, written while it hung, names it: {'match_that_backtracks' in text}")
    for gap in dump.gaps():
        print(f"the loop was away {gap.seconds:.2f} s and {gap.kind}")


def main() -> None:
    letters = letters_for(0.4)
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(serve(Path(folder) / "hang.txt", letters))


if __name__ == "__main__":
    main()
