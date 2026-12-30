"""Two keys out of larger documents, and what happens when a third one is read."""

from __future__ import annotations

from contextlib import closing

from velopt.database.project_keys import NotSelected, select_json_keys
from velopt.database.project_keys.benchmark import open_library


def main() -> None:
    with closing(open_library(100)) as connection:
        size = connection.execute("SELECT avg(length(body)) FROM documents").fetchone()[0]
        rows = select_json_keys(connection, "documents", "body", ["title", "state"])
    print(f"100 documents of about {size:,.0f} characters")
    for number in (1, 5, 7):
        document = rows[number][1]
        assert document is not None
        state = document.get("state", "(no such key)")
        print(f"{document['title']}: state {state}")
    second = rows[1][1]
    assert second is not None
    try:
        second.get("parts")
    except NotSelected as error:
        print(f"caught: {error}")


if __name__ == "__main__":
    main()
