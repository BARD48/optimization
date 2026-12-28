"""One query needs more memory. What does the session look like afterwards?"""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    from velopt.database.statement_setting import baseline, with_setting

    with db.connect() as connection:

        def now() -> str:
            row = connection.execute("SELECT current_setting('work_mem')").fetchone()
            return str(row[0]) if row else "?"

        connection.execute("SET work_mem = '8MB'")
        print(f"the session's value:         {now()}")
        with baseline.session_setting(connection, "work_mem", "64MB"):
            print(f"set and reset, in the block: {now()}")
        print(f"                  afterwards: {now()}")

        connection.execute("SET work_mem = '8MB'")
        with connection.transaction():
            with with_setting(connection, "work_mem", "64MB"):
                print(f"with_setting, in the block:  {now()}")
            print(f"  later in the transaction:  {now()}")
            try:
                with with_setting(connection, "work_mem", "64MB"):
                    raise KeyError("something else went wrong")
            except KeyError:
                print(f"  after an error:            {now()}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
