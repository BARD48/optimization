"""Count the calls of a function for documents in folders, some of them without a folder."""

from __future__ import annotations

from contextlib import closing

from velopt.database.once_per_group import baseline, per_group_function
from velopt.database.once_per_group.benchmark import label, open_library


def main() -> None:
    library = open_library(12)
    with closing(library.connection):
        each = label(baseline.per_group_function)(library)
        once = label(per_group_function)(library)
    print(f"{len(once.rows)} documents in 11 folders, some in none")
    print(f"once per row:    {each.calls} calls")
    print(f"once per parent: {once.calls} calls")
    print(f"same answers: {each.rows == once.rows}")


if __name__ == "__main__":
    main()
