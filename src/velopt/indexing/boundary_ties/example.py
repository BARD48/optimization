"""Five rows share the last place, and the source returns them in any order."""

from __future__ import annotations

import random
from operator import itemgetter

from velopt.indexing.boundary_ties import baseline, top_k_with_ties


def main() -> None:
    pick = random.Random(1)
    score, key = itemgetter(1), itemgetter(0)
    print("k = 3; ann has 9 points, bob to fay have 7 each, gil has 5")
    for _ in range(4):
        middle = [(name, 7) for name in ("bob", "cat", "dan", "eve", "fay")]
        pick.shuffle(middle)
        rows = [("ann", 9), *middle, ("gil", 5)]
        plain = [name for name, _ in baseline.cut_at_k(rows, 3, score=score, key=key).rows]
        found = top_k_with_ties(rows, 3, score=score, key=key)
        stable = [name for name, _ in found.rows]
        print(f"cut at 3: {', '.join(plain)}   with ties: {', '.join(stable)}, {found.read} read")
    short = top_k_with_ties(rows, 3, score=score, key=key, max_extra=1)
    print(f"only one more row allowed: complete = {short.complete}")


if __name__ == "__main__":
    main()
