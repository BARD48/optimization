"""Find the missing index of a small schema and see what a delete costs without it."""

from __future__ import annotations

from contextlib import closing

from velopt.database.foreign_key_index import ensure_reference_indexes, missing_reference_indexes
from velopt.database.foreign_key_index.benchmark import open_shop, run


def main() -> None:
    with closing(open_shop(5_000)) as connection:
        for gap in missing_reference_indexes(connection):
            print(f"{gap.table}({', '.join(gap.columns)}) refers to {gap.parent} without an index")
        before = run(connection)
        print(f"deleting {before.rows} customers: about {before.steps:,} steps")
        print(f"created: {ensure_reference_indexes(connection)}")
        after = run(connection)
        print(f"deleting {after.rows} customers: about {after.steps:,} steps")
        print(f"still missing: {missing_reference_indexes(connection)}")


if __name__ == "__main__":
    main()
