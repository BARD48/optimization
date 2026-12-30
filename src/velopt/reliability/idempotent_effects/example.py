"""The same payment arrives three times."""

from __future__ import annotations

import contextlib
import sqlite3

from velopt.reliability.idempotent_effects import EffectLog, EffectUnknown, KeyReused


def main() -> None:
    with contextlib.closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE account (cents INTEGER)")
        db.execute("INSERT INTO account VALUES (0)")
        db.commit()
        log = EffectLog(db)

        def book(connection: sqlite3.Connection) -> dict[str, int]:
            connection.execute("UPDATE account SET cents = cents + 500")
            (cents,) = connection.execute("SELECT cents FROM account").fetchone()
            return {"balance": cents}

        for delivery in range(1, 4):
            print(f"delivery {delivery}: {log.once('payment-1', {'cents': 500}, book)}")
        try:
            log.once("payment-1", {"cents": 9000}, book)
        except KeyReused as refusal:
            print(f"refused: {refusal}")

        def send_message() -> None:
            raise TimeoutError("no answer; did it arrive?")

        for attempt in (1, 2):
            try:
                log.once_outside("message-1", "hello", send_message)
            except (TimeoutError, EffectUnknown) as error:
                print(f"message, attempt {attempt}: {type(error).__name__}: {error}")
        log.settle("message-1", "arrived")  # after a look at the other side
        print(f"message, attempt 3: {log.once_outside('message-1', 'hello', send_message)}")


if __name__ == "__main__":
    main()
