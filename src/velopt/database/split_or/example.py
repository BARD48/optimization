"""The latest messages of a person, asked as one question and as two."""

from __future__ import annotations

from contextlib import closing

from velopt.database.split_or import baseline, either_column
from velopt.database.split_or.benchmark import find, open_mail


def main() -> None:
    with closing(open_mail(20_000)) as connection:
        one = find(baseline.either_column, connection)
        two = find(either_column, connection)
    print("20,000 messages, the last 20 that person 3 sent or received")
    print(f"or:                 about {one.steps:>7,} steps")
    print(f"two lookups merged: about {two.steps:>7,} steps")
    for key, sent, sender, receiver, _ in two.rows[:3]:
        print(f"  message {key} at {sent}: {sender} to {receiver}")
    print(f"same rows: {one.rows == two.rows}")


if __name__ == "__main__":
    main()
