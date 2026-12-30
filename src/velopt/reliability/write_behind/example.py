"""A thousand views of three pages, with a database that fails once."""

from __future__ import annotations

from collections.abc import Mapping

from velopt.reliability.write_behind import WriteBehind


def main() -> None:
    table: dict[str, float] = {}
    failures = iter([True])

    def write(sums: Mapping[str, float]) -> None:
        if next(failures, False):
            print(f"  write of {dict(sums)}: failed, kept in memory")
            raise ConnectionError("database restarts")
        for page, count in sums.items():
            table[page] = table.get(page, 0) + count
        print(f"  write of {dict(sums)}: done")

    with WriteBehind(write, interval=60, max_events=10_000) as views:
        for number in range(1000):
            views.add(("home", "home", "prices", "contact")[number % 4])
            if number in (299, 599):
                try:
                    views.flush()
                except ConnectionError as error:
                    print(f"  ({error})")
    print(f"1000 events, table: {table}, sum {sum(table.values()):.0f}")


if __name__ == "__main__":
    main()
