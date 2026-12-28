"""Hits for a reader with many rights, and for one with hardly any."""

from __future__ import annotations

from contextlib import closing

from velopt.database.membership_probe import baseline, visible_top
from velopt.database.membership_probe.benchmark import find, open_search


def main() -> None:
    for title, share in (("three quarters", 0.75), ("one in a thousand", 0.001)):
        search = open_search(20_000, share)
        with closing(search.connection):
            loaded = find(baseline.visible_top, search)
            asked = find(visible_top, search)
        print(f"reader may see {title} of 20,000 documents: {len(asked.keys)} of 10 hits found")
        print(f"  load all rights:   about {loaded.steps:>7,} steps")
        print(f"  ask per candidate: about {asked.steps:>7,} steps")
        print(f"  same hits: {loaded.keys == asked.keys}")


if __name__ == "__main__":
    main()
