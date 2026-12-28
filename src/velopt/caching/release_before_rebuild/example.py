"""Rebuild an index both ways and look which old one is still alive during the build."""

from __future__ import annotations

import weakref
from typing import Any

from velopt.caching.release_before_rebuild import ExclusiveSnapshot
from velopt.caching.release_before_rebuild.baseline import SwappedSnapshot


class Index(dict[int, str]):
    pass


def _rebuild(kind: Any) -> bool:
    now = [0.0]
    earlier: list[weakref.ref[Index]] = []
    old_was_alive = False

    def build(_: str) -> Index:
        nonlocal old_was_alive
        old_was_alive = any(ref() is not None for ref in earlier)
        index = Index(dict.fromkeys(range(1000), "x"))
        earlier.append(weakref.ref(index))
        return index

    snapshot = kind(build, max_age=60, clock=lambda: now[0])
    snapshot.get("index")
    now[0] = 60.0  # expired: nobody may use the first index any more
    snapshot.get("index")
    return old_was_alive


def main() -> None:
    print("is the expired index still in memory while the next one is built?")
    print(f"build, then swap:    {_rebuild(SwappedSnapshot)}")
    print(f"release, then build: {_rebuild(ExclusiveSnapshot)}")


if __name__ == "__main__":
    main()
