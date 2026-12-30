"""Places nearby: how often the function runs, and a band that is too narrow."""

from __future__ import annotations

from contextlib import closing

from velopt.database.implied_condition import NotImplied, baseline, check_implied, with_implied
from velopt.database.implied_condition.benchmark import EXACT, HERE, IMPLIED, near, open_map


def main() -> None:
    where = open_map(5_000)
    with closing(where.connection) as connection:
        for name, select in (
            ("function alone", baseline.with_implied),
            ("with a band", with_implied),
        ):
            found = near(select)(where)
            print(f"{name:<15} {len(found.rows)} places, {found.calls:,} calls of distance()")
        samples = [{**HERE, "km": km} for km in (1, 50, 400)]
        tried = check_implied(connection, "places", exact=EXACT, implied=IMPLIED, samples=samples)
        print(f"the band loses nothing, tried with {tried} distances")
        narrow = IMPLIED.replace("111.1", "150.0")
        try:
            check_implied(connection, "places", exact=EXACT, implied=narrow, samples=samples)
        except NotImplied as error:
            print(f"a narrower band loses {error.row['name']} at {error.parameters['km']} km")


if __name__ == "__main__":
    main()
