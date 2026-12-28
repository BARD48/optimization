"""Passages with their documents: how much text arrives, and who shares it."""

from __future__ import annotations

from contextlib import closing

from velopt.database.parent_once import baseline, children_with_parents
from velopt.database.parent_once.benchmark import load, open_library, parent_characters


def main() -> None:
    with closing(open_library(50)) as connection:
        flat = load(baseline.children_with_parents)(connection)
        shared = load(children_with_parents)(connection)
    print(f"{len(shared)} passages of 50 documents")
    for name, pairs in (("flat join", flat), ("parents once", shared)):
        received = int(parent_characters(pairs)["parent_characters"])
        print(f"{name:<13} {received:>10,} characters of document text received")
    print(f"same pairs: {flat == shared}")


if __name__ == "__main__":
    main()
