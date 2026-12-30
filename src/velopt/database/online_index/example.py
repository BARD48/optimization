"""An index is described, described again, changed, and repaired."""

from __future__ import annotations

from velopt.database._postgres import Scratch, scratch, unavailable


def show(db: Scratch) -> None:
    import psycopg

    from velopt.database.online_index import baseline, ensure_index

    with db.connect() as connection:
        connection.execute("CREATE TABLE item (id bigint, title text)")
        connection.execute(
            "INSERT INTO item SELECT n / 2, 'title ' || n FROM generate_series(1, 2000) n"
        )

        def definition() -> str:
            row = connection.execute(
                "SELECT split_part(pg_get_indexdef('item_find'::regclass), ' USING ', 2)"
            ).fetchone()
            return str(row[0]) if row else "?"

        for text in ("(title)", "( title )", "(lower(title), id)"):
            outcome = ensure_index(connection, "item", "item_find", text)
            print(f"{text:<20} {outcome:<9} the index is: {definition()}")
        baseline.create_index(connection, "item", "item_find", "(id)")
        print(f"{'(id)':<20} IF NOT EXISTS keeps:    {definition()}")

        try:
            connection.execute("CREATE UNIQUE INDEX CONCURRENTLY item_one ON item (id)")
        except psycopg.errors.UniqueViolation:
            print("a unique index failed and left an invalid one behind")
        connection.execute("DELETE FROM item a USING item b WHERE a.id = b.id AND a.ctid > b.ctid")
        outcome = ensure_index(connection, "item", "item_one", "(id)", unique=True)
        print(f"after cleaning up the data: {outcome}")


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    with scratch() as db:
        show(db)


if __name__ == "__main__":
    main()
