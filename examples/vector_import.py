"""Import vectors from JSON answers into a database, and do nothing the second time.

Each answer is parsed, cut, normalised and printed in one pass, the rows go in with a few
statements, and a manifest remembers which answers have been imported already.

    python examples/vector_import.py
"""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

from velopt.bench.data import vector_answer
from velopt.database import insert_many
from velopt.indexing import Manifest
from velopt.vectors import vectors_to_text

DIMENSIONS = 64


def import_answers(connection: sqlite3.Connection, folder: Path, answers: dict[str, bytes]) -> str:
    def add(name: object, content: bytes) -> None:
        rows = vectors_to_text(content, dims=DIMENSIONS, normalize=True)
        with connection:
            connection.execute("DELETE FROM vectors WHERE source = ?", (name,))
            insert_many(
                connection,
                "vectors",
                ("source", "place", "vector"),
                ((name, place, text) for place, text in enumerate(rows)),
            )

    def remove(name: object) -> None:
        with connection:
            connection.execute("DELETE FROM vectors WHERE source = ?", (name,))

    def clear() -> None:
        with connection:
            connection.execute("DELETE FROM vectors")

    manifest = Manifest(folder / "imported", version=f"dims-{DIMENSIONS}-unit")
    report = manifest.run(answers, add, remove, clear)
    return f"imported {len(report.added) + len(report.changed)}, unchanged {report.unchanged}"


def main() -> None:
    answers = {f"batch-{n}.json": vector_answer(32, 256, seed=n) for n in range(6)}
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        connection = sqlite3.connect(folder / "vectors.db")
        connection.execute(
            "CREATE TABLE vectors (source TEXT, place INTEGER, vector TEXT,"
            " PRIMARY KEY (source, place))"
        )
        print("first run: ", import_answers(connection, folder, answers))
        print("second run:", import_answers(connection, folder, answers))
        answers["batch-2.json"] = vector_answer(32, 256, seed=99)
        del answers["batch-5.json"]
        print("one new, one gone:", import_answers(connection, folder, answers))
        print("rows:", connection.execute("SELECT count(*) FROM vectors").fetchone()[0])
        connection.close()


if __name__ == "__main__":
    main()
