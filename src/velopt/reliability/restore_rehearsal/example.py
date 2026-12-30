"""One good backup, and two that only look good."""

from __future__ import annotations

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from velopt.reliability.restore_rehearsal import rehearse_restore, write_backup


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "uploads").mkdir()
        with closing(sqlite3.connect(root / "app.sqlite")) as db, db:
            db.execute("CREATE TABLE document (id INTEGER PRIMARY KEY, title TEXT, file TEXT)")
            for number in range(1, 6):
                (root / "uploads" / f"{number}.txt").write_text(f"page of document {number}")
                row = (number, f"document {number}", f"{number}.txt")
                db.execute("INSERT INTO document VALUES (?, ?, ?)", row)

        for name in ("good", "without a file", "with a changed row"):
            write_backup(
                root / "app.sqlite",
                root / "uploads",
                root / name,
                names="SELECT file FROM document",
            )
        (root / "without a file" / "files" / "3.txt").unlink()
        with closing(sqlite3.connect(root / "with a changed row" / "data.sqlite")) as db, db:
            db.execute("UPDATE document SET title = '' WHERE id = 2")

        for name in ("good", "without a file", "with a changed row"):
            result = rehearse_restore(root / name, scratch=root)
            print(f"backup {name}: {'restored' if result.ok else 'NOT USABLE'}")
            for problem in result.problems:
                print("   ", problem.split(":")[0])
        print("left behind:", [path.name for path in root.glob("rehearsal-*")])


if __name__ == "__main__":
    main()
