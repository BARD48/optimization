"""A query whose best document holds no rare word: the shortcut misses it."""

from __future__ import annotations

from experiments.indexing.rare_terms_first import RareFirstIndex
from experiments.indexing.rare_terms_first.baseline import FullIndex


def main() -> None:
    # Documents 0 and 1 hold the rare word; 2 is about the two common ones; the rest is filler.
    documents = [{"rare": 1.0}, {"rare": 1.2, "red": 0.1}, {"red": 0.9, "apple": 0.9}]
    documents += [{"red": 0.3} if number % 2 else {"apple": 0.3} for number in range(97)]
    query = {"rare": 1.0, "red": 1.0, "apple": 1.0}
    exact = FullIndex(documents).search(query, 2)
    print(f"all terms:     {exact.hits}, {exact.scored} scored")
    index = RareFirstIndex(documents)
    for enough in (2, 50, 100):
        found = index.search(query, 2, enough=enough)
        lost = len({d for d, _ in exact.hits} - {d for d, _ in found.hits})
        print(
            f"enough = {enough:>3}:  {found.hits}, {found.scored} scored, "
            f"complete={found.complete}, lost={lost}"
        )


if __name__ == "__main__":
    main()
