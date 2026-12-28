"""An order with a mail and a voucher, in which something fails."""

from __future__ import annotations

import contextlib
import sqlite3

from velopt.reliability.after_commit import AfterCommit


def main() -> None:
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("CREATE TABLE log (what TEXT)")
    work = AfterCommit(
        db.execute, on_error=lambda hook, error: print(f"  hook failed: {error}, work is kept")
    )

    def unreachable() -> None:
        raise ConnectionError("statistics server")

    def order(name: str, *, voucher_works: bool, paid: bool) -> None:
        print(name)
        with contextlib.suppress(ValueError), work.atomic():
            db.execute("INSERT INTO log VALUES (?)", (f"{name}: order",))
            work.on_commit(unreachable)
            work.on_commit(lambda: print("  mail: thank you for your order"))
            with contextlib.suppress(LookupError), work.atomic():
                db.execute("INSERT INTO log VALUES (?)", (f"{name}: voucher",))
                work.on_commit(lambda: print("  mail: here is your voucher"))
                if not voucher_works:
                    raise LookupError
            if not paid:
                raise ValueError
        rows = [what for (what,) in db.execute("SELECT what FROM log")]
        print(f"  rows: {rows}")
        db.execute("DELETE FROM log")

    order("all is well", voucher_works=True, paid=True)
    order("voucher undone", voucher_works=False, paid=True)
    order("not paid", voucher_works=True, paid=False)
    db.close()


if __name__ == "__main__":
    main()
