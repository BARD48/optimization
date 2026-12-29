"""One rare word can outweigh two other words, and the strict tiers do not know that."""

from __future__ import annotations

from experiments.indexing.strict_first_tiers import StrictFirstIndex
from experiments.indexing.strict_first_tiers.baseline import ExhaustiveIndex


def main() -> None:
    documents = [{"quartz": 6.0}]
    documents += [{"red": 1.0, "apple": 1.0} for _ in range(5)]
    documents += [{"plum": 0.3} for _ in range(94)]
    query = {"quartz": 1.0, "red": 1.0, "apple": 1.0}
    print("exhaustive:", ExhaustiveIndex(documents).search(query, 3).hits)
    index = StrictFirstIndex(documents)
    for budget in (3, 6, 200):
        found = index.search(query, 3, budget=budget)
        print(f"budget {budget:>3}: {found.hits}, {found.scored} scored, {found.complete=}")


if __name__ == "__main__":
    main()
