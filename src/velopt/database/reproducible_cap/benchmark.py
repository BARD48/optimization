"""The same question to three copies of the same rows that differ only in their indexes."""

from __future__ import annotations

import random
import sqlite3
from collections.abc import Callable
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database.reproducible_cap import baseline, optimized

INDEXES = ("", "CREATE INDEX i ON player (team, score)", "CREATE INDEX i ON player (score, name)")
Answers = list[list[tuple[Any, ...]]]


def _open(count: int) -> list[sqlite3.Connection]:
    copies = []
    for index in INDEXES:
        pick = random.Random(count)
        connection = sqlite3.connect(":memory:")
        connection.execute(
            "CREATE TABLE player (id INTEGER PRIMARY KEY, name TEXT, team INTEGER, score INTEGER)"
        )
        connection.executemany(
            "INSERT INTO player (name, team, score) VALUES (?, ?, ?)",
            ((f"p{pick.random()}", pick.randrange(4), pick.randrange(100)) for _ in range(count)),
        )
        connection.execute(index)
        connection.commit()
        copies.append(connection)
    return copies


def _close(copies: list[sqlite3.Connection]) -> None:
    for connection in copies:
        connection.close()


def _run(read: Callable[..., list[tuple[Any, ...]]]) -> Callable[[Any], Answers]:
    def run(copies: list[sqlite3.Connection]) -> Answers:
        return [
            read(
                *(connection, "player", 50),
                order=["-score"],
                columns=["id", "score"],
                where="team = ?",
                parameters=(2,),
            )
            for connection in copies
        ]

    return run


def _same_scores(expected: Answers, result: Answers) -> bool:
    """Which of several equal rows is taken may differ; the scores may not."""
    return [[row[1] for row in rows] for rows in expected] == [
        [row[1] for row in rows] for rows in result
    ]


SUITE = Suite(
    technique="database.reproducible_cap",
    variants=(
        Variant("limit alone", _run(baseline.plain_limit), _open, _close),
        Variant("unique last key", _run(optimized.stable_limit), _open, _close),
    ),
    datasets={"small": lambda: 2_000, "medium": lambda: 20_000, "large": lambda: 100_000},
    equivalent=_same_scores,
    observe=lambda answers: {"different_answers": len({frozenset(rows) for rows in answers})},
    time_is_secondary=True,
    notes="three copies of one table with other indexes are asked; one answer is the right number",
)
