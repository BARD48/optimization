"""When children are rare, and when they are not."""

from __future__ import annotations

from contextlib import closing

from velopt.database.small_side_first import baseline, parents_of_rare_children
from velopt.database.small_side_first.benchmark import find, open_shop


def main() -> None:
    for title, complaints in (("20 complaints", 20), ("30,000 complaints", 30_000)):
        with closing(open_shop(10_000, complaints)) as connection:
            asked = find(baseline.parents_of_rare_children, connection)
            looked = find(parents_of_rare_children, connection)
        print(f"10,000 orders, {title}: {len(looked.rows):,} orders found")
        print(f"  ask every parent:    about {asked.steps:>9,} steps")
        print(f"  start from children: about {looked.steps:>9,} steps")
        print(f"  same rows: {asked.rows == looked.rows}")


if __name__ == "__main__":
    main()
