"""Customers with a paid order, by join and by EXISTS."""

from __future__ import annotations

from contextlib import closing

from velopt.database.exists_not_join import baseline, parents_with_child
from velopt.database.exists_not_join.benchmark import ORDERS_EACH, find, open_shop


def main() -> None:
    with closing(open_shop(500)) as connection:
        joined = find(baseline.parents_with_child, connection)
        asked = find(parents_with_child, connection)
    print(f"500 customers with about {ORDERS_EACH} orders each")
    print(f"join and distinct: {len(joined.rows)} customers, about {joined.steps:>8,} steps")
    print(f"exists:            {len(asked.rows)} customers, about {asked.steps:>8,} steps")
    print(f"same rows in the same order: {joined.rows == asked.rows}")


if __name__ == "__main__":
    main()
