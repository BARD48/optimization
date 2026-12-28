"""An answer in small pieces to a reader who loses the connection a few times."""

from __future__ import annotations

import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.reliability.deterministic_run_log.baseline import stream_directly
from velopt.reliability.deterministic_run_log.optimized import ResumableLog


@dataclass(frozen=True)
class Answer:
    pieces: list[str]
    drops: list[int]


@dataclass(frozen=True)
class Delivered:
    text: str
    produced: int
    log_writes: int


def answer(pieces: int) -> Answer:
    """The connection is lost after a third, after half and shortly before the end."""
    text = [f"{word} " for word in words(pieces)]
    return Answer(text, [pieces // 3, pieces // 2, pieces - 5])


def _direct(given: Answer) -> Delivered:
    done = stream_directly(lambda: given.pieces, given.drops)
    return Delivered(done.text, done.produced, 0)


def _logged(piece_chars: int) -> Callable[[Answer], Delivered]:
    def run(given: Answer) -> Delivered:
        received, position = [], 0
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "runs.db"
            with ResumableLog(path) as log:
                with log.start("run", piece_chars=piece_chars, piece_seconds=60) as writer:
                    for number, piece in enumerate(given.pieces, 1):
                        writer.write(piece)
                        if number in given.drops:  # reads what there is, then is cut off
                            part = log.read("run", position)
                            received.append(part.text)
                            position = part.position
                for part in log.follow("run", position):
                    received.append(part.text)
            with closing(sqlite3.connect(path)) as db:
                (writes,) = db.execute("SELECT count(*) FROM pieces").fetchone()
        return Delivered("".join(received), len(given.pieces), writes)

    return run


SUITE = Suite(
    technique="reliability.deterministic_run_log",
    variants=(
        Variant("direct stream", _direct),
        Variant("log, every piece", _logged(1)),
        Variant("log, 200 characters", _logged(200)),
    ),
    datasets={
        "small": lambda: answer(100),
        "medium": lambda: answer(500),
        "large": lambda: answer(1_500),
    },
    equivalent=lambda a, b: a.text == b.text,
    observe=lambda delivered: {
        "pieces_produced": delivered.produced,
        "log_writes": delivered.log_writes,
    },
    time_is_secondary=True,
    notes="making a piece costs nothing here; in a real program that is the expensive part",
)
