"""An order with its lines, and one line that the server refuses."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    from velopt.database.pipelined_writes import Step, WriteFailed, reserve_ids, write_family

    with db.connect() as connection:
        connection.execute(
            "CREATE TABLE orders (id serial PRIMARY KEY, customer text);"
            "CREATE TABLE line"
            " (order_id integer REFERENCES orders, amount integer CHECK (amount > 0))"
        )
        add_order = "INSERT INTO orders VALUES (%s, %s)"
        add_line = "INSERT INTO line VALUES (%s, %s)"

        orders = reserve_ids(connection, "orders", "id", 2)
        written = write_family(
            connection,
            [
                Step("orders", add_order, [(key, f"customer {key}") for key in orders]),
                Step("lines", add_line, [(key, n) for key in orders for n in range(1, 101)]),
            ],
        )
        print(f"written: {written}")

        (key,) = reserve_ids(connection, "orders", "id", 1)
        try:
            write_family(
                connection,
                [
                    Step("orders", add_order, [(key, "careless")]),
                    Step("lines", add_line, [(key, 5), (key, 6), (key, -1), (key, 7)]),
                ],
            )
        except WriteFailed as error:
            print(f"refused: {error}")
            print(f"because: {type(error.__cause__).__name__}")
        rows = connection.execute("SELECT count(*) FROM orders").fetchone()
        print(f"orders in the table: {rows[0] if rows else '?'}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
