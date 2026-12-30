"""A forgotten transaction, a pool, and somebody who waits for a row."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    import psycopg

    from velopt.database.idle_transaction_limit import (
        Unguarded,
        baseline,
        guard_session,
        verify_idle_limit,
    )

    with db.connect() as other:
        other.execute("CREATE TABLE item AS SELECT 1 AS id, 0 AS n")
        other.execute("SET lock_timeout = '300ms'")

        def somebody_else() -> str:
            try:
                other.execute("UPDATE item SET n = n + 1")
            except psycopg.errors.LockNotAvailable:
                return "gives up, the row is still locked"
            return "gets the row"

        with baseline.open_session(db.dsn) as forgotten:
            try:
                verify_idle_limit(forgotten, at_most=30)
            except Unguarded as error:
                print(f"no limit:   {error}")
            forgotten.execute("UPDATE item SET n = 10")
            print(f"            somebody else {somebody_else()}")

        forgotten = baseline.open_session(db.dsn)
        guard_session(forgotten, 0.05)
        print(f"with limit: {verify_idle_limit(forgotten, at_most=30):g} s")
        forgotten.execute("UPDATE item SET n = 10")
        print(f"            somebody else {somebody_else()}")
        try:
            forgotten.execute("SELECT 1")
        except psycopg.Error as error:
            print(f"            the forgotten session: {type(error).__name__}")
        forgotten.close()


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
