"""Two batches that share keys, as they are and in lock order; written if a server is there."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable
from velopt.database.ordered_writes import in_lock_order, keep_last

FIRST = [("pear", 1), ("apple", 2), ("pear", 3)]
SECOND = [("apple", 4), ("Zebra", 5), ("pear", 6)]


def show(db: Scratch) -> None:
    from velopt.database.ordered_writes import lock_in_order, upsert_in_order

    with db.connect() as connection:
        connection.execute("CREATE TABLE stock (name text PRIMARY KEY, amount integer)")
        for batch in (FIRST, SECOND):
            written = upsert_in_order(
                connection, "stock", ["name"], ["amount"], batch, merge=keep_last
            )
            print(f"written: {written} rows")
        with connection.transaction():
            locked = lock_in_order(connection, "stock", ["name"], [("pear",), ("Zebra",)])
            print(f"locked before a large update, in this order: {locked}")


def main() -> None:
    for batch in (FIRST, SECOND):
        print(f"given {batch}\n  written as {in_lock_order(batch, merge=keep_last)}")
    print("both writers meet the shared keys in the same order, so one only waits")
    reason = unavailable()
    if reason:
        print(f"nothing is written: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
