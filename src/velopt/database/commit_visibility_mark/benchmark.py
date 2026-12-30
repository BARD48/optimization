"""A reader keeps a copy of a table by asking for changes, while writers overlap."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable

WRITERS = 4


@dataclass
class State:
    schema: Any
    reader: Any
    writers: list[Any]
    steps: int


class Result(NamedTuple):
    rows: list[tuple[int, int]]
    missed: int


def _setup(marks: bool) -> Callable[[int], State]:
    def setup(steps: int) -> State:
        from velopt.database.commit_visibility_mark import baseline, optimized

        schema = scratch()
        db = schema.__enter__()
        reader = db.connect()
        reader.execute("CREATE TABLE price (id integer PRIMARY KEY, amount integer)")
        reader.execute("INSERT INTO price SELECT n, 0 FROM generate_series(0, 999) n")
        (optimized.track_changes if marks else baseline.number_changes)(reader, "price")
        reader.execute(f"CREATE INDEX ON price ({optimized.COLUMN if marks else 'version'})")
        writers = [db.connect(autocommit=False) for _ in range(WRITERS)]
        return State(schema, reader, writers, steps)

    return setup


def _teardown(state: State) -> None:
    for connection in (state.reader, *state.writers):
        connection.close()
    state.schema.__exit__(None, None, None)


def _follow(marks: bool, reader: Any) -> Callable[[], dict[int, int]]:
    """What the reader does again and again; ``copy`` is its picture of the table."""
    from velopt.database.commit_visibility_mark import baseline, optimized

    copy: dict[int, int] = {}
    mark = optimized.VisibilityMark.take(reader) if marks else None
    position = -1 if marks else baseline.position(reader, "price")
    copy.update(reader.execute("SELECT id, amount FROM price").fetchall())

    def look() -> dict[int, int]:
        nonlocal mark, position
        if mark is not None:
            following = optimized.VisibilityMark.take(reader)
            rows = mark.changed(reader, "price", ["id", "amount"])
            mark = following
        else:
            rows = baseline.changed_after(reader, "price", ["id", "amount", "version"], position)
            position = max([position, *(row[2] for row in rows)])
        copy.update((row[0], row[1]) for row in rows)
        return copy

    return look


def _variant(marks: bool) -> Callable[[State], Result]:
    def run(state: State) -> Result:
        pick = random.Random(state.steps)
        look = _follow(marks, state.reader)
        for step in range(state.steps):
            number = pick.randrange(WRITERS)
            writer = state.writers[number]
            # Every writer has rows of its own, so that none waits for another.
            row = pick.randrange(1000 // WRITERS) * WRITERS + number
            writer.execute("UPDATE price SET amount = %s WHERE id = %s", (step, row))
            if pick.random() < 0.5:
                writer.commit()
            if step % 3 == 0:
                look()
        for writer in state.writers:
            writer.commit()
        copy = look()
        rows = state.reader.execute("SELECT id, amount FROM price ORDER BY id").fetchall()
        return Result(rows, sum(copy[key] != amount for key, amount in rows))

    return run


SUITE = Suite(
    technique="database.commit_visibility_mark",
    variants=(
        Variant("highest number", _variant(False), _setup(False), _teardown, unavailable),
        Variant("snapshot mark", _variant(True), _setup(True), _teardown, unavailable),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 150, "large": lambda: 500},
    equivalent=lambda a, b: a.rows == b.rows,
    observe=lambda result: {"rows_missed": result.missed},
    time_is_secondary=True,
    notes="rows_missed counts the rows of the reader's copy that are wrong at the end",
)
