"""Sum up a text column that is mostly, but not always, a number."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable

VALUES = ["12", " 7.5 ", "1e3", "", "n/a", "12,50", "NaN", "1e999999", None]


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return

    from experiments.database.convert_without_exceptions import baseline, optimized

    with scratch() as db, db.connect() as connection:
        baseline.create_converter(connection, "with_exception", "numeric")
        optimized.create_converter(connection, "asks_first", "numeric")
        rows = connection.execute(
            "SELECT value, with_exception(value), asks_first(value) FROM unnest(%s::text[]) value",
            (VALUES,),
        ).fetchall()
        for value, caught, asked in rows:
            print(f"{value!s:10} {caught!s:8} {asked!s:8}")


if __name__ == "__main__":
    main()
