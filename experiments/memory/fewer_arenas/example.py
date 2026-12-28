"""Run a child with several threads, with a limit of arenas where that exists."""

from __future__ import annotations

from experiments.memory.fewer_arenas import (
    UnsupportedAllocator,
    arena_environment,
    baseline,
)
from experiments.memory.fewer_arenas.benchmark import Load, in_child


def main() -> None:
    load = Load(threads=4, blocks=500)
    usual = in_child(load, baseline.plain_environment())
    print("default arenas:", usual)
    try:
        environment = arena_environment(2)
    except UnsupportedAllocator as reason:
        print("no limit set:  ", reason)
        return
    fewer = in_child(load, environment)
    print("two arenas:    ", fewer)
    print("same result:", fewer.checksum == usual.checksum)


if __name__ == "__main__":
    main()
