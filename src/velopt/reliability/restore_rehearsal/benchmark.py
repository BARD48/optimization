"""Backups with one planted damage each, and some good ones. Who notices?"""

from __future__ import annotations

import random
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.restore_rehearsal import baseline, optimized

DAMAGES = ("none", "missing file", "short file", "other value", "lost row", "short database")


@dataclass(frozen=True)
class Backups:
    folder: tempfile.TemporaryDirectory[str]
    places: dict[str, Path]


def _backups(rows: int) -> Backups:
    folder = tempfile.TemporaryDirectory(prefix="velopt-")
    root, pick = Path(folder.name), random.Random(rows)
    (root / "uploads").mkdir()
    with closing(sqlite3.connect(root / "app.sqlite")) as db, db:
        db.execute("CREATE TABLE document (id INTEGER PRIMARY KEY, title TEXT, file TEXT)")
        db.execute("CREATE TABLE page (document INTEGER, number INTEGER, text TEXT)")
        for number in range(max(4, rows // 100)):
            (root / "uploads" / f"{number}.bin").write_bytes(pick.randbytes(20_000))
            row = (number, f"document {number}", f"{number}.bin")
            db.execute("INSERT INTO document VALUES (?, ?, ?)", row)
        db.executemany(
            "INSERT INTO page VALUES (?, ?, ?)",
            ((number % 7, number, f"text of page {number} " * 5) for number in range(rows)),
        )
    places = {}
    for damage in DAMAGES:
        places[damage] = place = root / damage
        optimized.write_backup(
            root / "app.sqlite", root / "uploads", place, names="SELECT file FROM document"
        )
        _damage(place, damage)
    return Backups(folder, places)


def _damage(place: Path, damage: str) -> None:
    file, database = place / "files" / "2.bin", place / "data.sqlite"
    match damage:
        case "missing file":
            file.unlink()
        case "short file":
            file.write_bytes(file.read_bytes()[:9000])
        case "short database":
            database.write_bytes(database.read_bytes()[: database.stat().st_size // 2])
        case "other value" | "lost row":
            with closing(sqlite3.connect(database)) as db, db:
                if damage == "lost row":
                    db.execute("DELETE FROM page WHERE number = 3")
                else:
                    db.execute("UPDATE page SET text = '' WHERE number = 3")


def _verdicts(check: Callable[[Path], bool]) -> Callable[[Backups], dict[str, bool]]:
    return lambda backups: {damage: check(place) for damage, place in backups.places.items()}


SUITE = Suite(
    technique="reliability.restore_rehearsal",
    variants=(
        Variant("finished and not empty", _verdicts(baseline.looks_finished)),
        Variant(
            "restored and compared", _verdicts(lambda place: optimized.rehearse_restore(place).ok)
        ),
    ),
    datasets={
        "small": lambda: _backups(200),
        "medium": lambda: _backups(5_000),
        "large": lambda: _backups(30_000),
    },
    equivalent=lambda expected, result: expected["none"] and result["none"],
    observe=lambda verdicts: {
        "damaged_backups": len(DAMAGES) - 1,
        "damage_noticed": sum(not good for damage, good in verdicts.items() if damage != "none"),
        "good_backups_refused": int(not verdicts["none"]),
    },
    time_is_secondary=True,
    notes="both must accept the good backup; the time is for six rehearsals",
)
