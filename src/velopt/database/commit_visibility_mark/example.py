"""A slow writer takes its number first and commits last."""

from __future__ import annotations

from velopt.database._postgres import scratch, unavailable


def main() -> None:
    reason = unavailable()
    if reason:
        print(f"this example needs a server: {reason}")
        return
    from velopt.database.commit_visibility_mark import VisibilityMark, baseline, track_changes

    with (
        scratch() as db,
        db.connect() as reader,
        db.connect() as quick,
        db.connect(autocommit=False) as slow,
    ):
        reader.execute("CREATE TABLE price (item text PRIMARY KEY, amount integer)")
        track_changes(reader, "price")
        baseline.number_changes(reader, "price")

        slow.execute("INSERT INTO price VALUES ('written first', 1)")
        quick.execute("INSERT INTO price VALUES ('written second', 2)")

        mark = VisibilityMark.take(reader)  # before the first read
        print("computed from:", reader.execute("SELECT item, amount FROM price").fetchall())
        position = baseline.position(reader, "price")

        slow.commit()
        missed = baseline.changed_after(reader, "price", ["item"], position)
        print(f"changed after number {position}:", missed)
        print("changed since the mark:  ", mark.changed(reader, "price", ["item"]))
        print("the mark is only a text: ", mark.snapshot)


if __name__ == "__main__":
    main()
