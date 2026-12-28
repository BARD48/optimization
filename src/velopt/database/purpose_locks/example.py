"""Two jobs about the same order: under one row lock, and under a lock per purpose."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    import psycopg

    from velopt.database.purpose_locks import LockBusy, baseline, lock_number, named_lock

    with db.connect() as one, db.connect() as two:
        one.execute("CREATE TABLE orders (id integer PRIMARY KEY)")
        one.execute("CREATE TABLE line (order_id integer REFERENCES orders)")
        one.execute("INSERT INTO orders VALUES (7)")
        two.execute("SET lock_timeout = '100ms'")

        with baseline.parent_lock(one, "orders", 7):
            try:
                two.execute("INSERT INTO line VALUES (7)")
            except psycopg.errors.LockNotAvailable:
                print("row lock:     while the mail is sent, nobody can add a line")

        with named_lock(one, "mail", 7):
            two.execute("INSERT INTO line VALUES (7)")
            with named_lock(two, "renumber", 7, wait_seconds=0.1):
                print("purpose lock: while the mail is sent, lines are added and numbered")
            try:
                with named_lock(two, "mail", 7, wait_seconds=0.1):
                    print("never printed")
            except LockBusy as error:
                print(f"              but the mail is sent once: {error}")
        print(f"the number behind it: {lock_number('mail', 7)}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
