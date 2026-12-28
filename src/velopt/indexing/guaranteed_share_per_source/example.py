"""A light source never gets into the pool until it has a place of its own."""

from __future__ import annotations

from velopt.indexing.guaranteed_share_per_source import merge_with_floor, reachable_sources


def main() -> None:
    lists = {
        "text": [f"t{n}" for n in range(10)],
        "vectors": [f"v{n}" for n in range(10)],
        "titles": ["the-one-title-hit", "h1", "h2"],
    }
    weights = {"text": 1.0, "vectors": 1.0, "titles": 0.3}
    lengths = {name: len(items) for name, items in lists.items()}
    alone = reachable_sources(lengths, weights=weights, size=8, floor=0)
    print(f"can reach a pool of 8 by weight alone: {sorted(alone)}")
    for floor in (0, 1):
        pool = merge_with_floor(lists, weights=weights, size=8, floor=floor)
        print(f"floor {floor}: {[claim.item for claim in pool]}")


if __name__ == "__main__":
    main()
