"""Three tenths, added in two orders."""

from __future__ import annotations

from velopt.indexing.stable_scores import baseline, rank_key, stable_sum


def main() -> None:
    parts = {"left": [0.1, 0.2, 0.3], "right": [0.3, 0.2, 0.1]}  # the same score in truth
    plain = {name: baseline.running_sum(terms) for name, terms in parts.items()}
    exact = {name: stable_sum(terms) for name, terms in parts.items()}
    print(f"added as they come: {plain}, equal: {plain['left'] == plain['right']}")
    print(f"rounded once:       {exact}, equal: {exact['left'] == exact['right']}")
    print("order, best first; equal scores should be ordered by name:")
    print(f"  by the plain sum:   {sorted(plain, key=lambda n: (-plain[n], n))}")
    swapped = {"left": plain["right"], "right": plain["left"]}
    print(f"  terms swapped:      {sorted(swapped, key=lambda n: (-swapped[n], n))}")
    print(f"  with rank_key:      {sorted(swapped, key=lambda n: rank_key(swapped[n], n))}")
    near = (0.12345678949999, 0.12345678950001)
    print(f"a border of the rounding stays one: {[rank_key(score, 0)[0] for score in near]}")


if __name__ == "__main__":
    main()
