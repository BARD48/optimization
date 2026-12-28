"""A long query runs, a column is added, and somebody only wants to read."""

from __future__ import annotations

import threading
import time

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    import psycopg

    from velopt.database.bounded_lock_wait import baseline, change_schema

    with db.connect() as report, db.connect() as migrator, db.connect() as visitor:
        report.execute("CREATE TABLE item AS SELECT n FROM generate_series(1, 10) n")
        visitor.execute("SET statement_timeout = '150ms'")

        def visit() -> str:
            try:
                visitor.execute("SELECT count(*) FROM item")
            except psycopg.errors.QueryCanceled:
                return "still waiting after 150 ms"
            return "served"

        def while_the_report_runs(change: threading.Thread) -> str:
            with report.transaction():
                report.execute("SELECT count(*) FROM item")
                change.start()
                time.sleep(0.05)  # by now the change has asked for its lock
                answer = visit()
            change.join()
            return answer

        waits = threading.Thread(
            target=baseline.alter, args=(migrator, ["ALTER TABLE item ADD COLUMN a integer"])
        )
        print(f"plain ALTER TABLE: a visitor is {while_the_report_runs(waits)}")

        change = ["ALTER TABLE item ADD COLUMN b integer"]
        steps_back = threading.Thread(
            target=change_schema,
            args=(migrator, "add b", change),
            kwargs={"lock_seconds": 0.02, "first_pause": 0.02, "attempts": 100},
        )
        print(f"change_schema:     a visitor is {while_the_report_runs(steps_back)}")
        print(f"applied again:     {change_schema(migrator, 'add b', change)}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
