"""Uploads of mixed sizes over a line that breaks now and then in the middle of a body.

When a body cannot be sent again, its source has to be produced anew, which here means computing
the content a second time. Every upload must arrive complete in the end.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.io.replayable_body.baseline import OneShotBody
from velopt.io.replayable_body.optimized import ReplayableBody

LIMIT = 1 << 16
PIECE = 1 << 11


@dataclass(frozen=True)
class Upload:
    seed: int
    pieces: int
    #: The first attempt breaks after so many pieces; 0 means that it does not.
    breaks_after: int


@dataclass(frozen=True)
class Outcome:
    digests: list[str]
    sources_made: int


def _uploads(count: int) -> list[Upload]:
    pick = random.Random(count)
    uploads = []
    for seed in range(count):
        pieces = pick.choice([1, 2, 4, 8, 16, 100])
        fails = pick.random() < 0.5
        uploads.append(Upload(seed, pieces, pick.randint(1, pieces) if fails else 0))
    return uploads


def _content(upload: Upload) -> Iterator[bytes]:
    pick = random.Random(upload.seed)
    for _ in range(upload.pieces):
        yield pick.randbytes(PIECE)


def _send(body: Iterable[bytes], breaks_after: int) -> str:
    digest = hashlib.sha256()
    for number, piece in enumerate(body, 1):
        digest.update(piece)
        if number == breaks_after:
            raise ConnectionResetError
    return digest.hexdigest()


def _with(
    hold: Callable[[Iterator[bytes]], OneShotBody | ReplayableBody],
) -> Callable[[list[Upload]], Outcome]:
    def run(uploads: list[Upload]) -> Outcome:
        digests, made = [], 0
        for upload in uploads:
            body, made = hold(_content(upload)), made + 1
            try:
                digests.append(_send(body, upload.breaks_after))
            except ConnectionResetError:
                if not body.replayable:
                    body, made = hold(_content(upload)), made + 1
                digests.append(_send(body, 0))
        return Outcome(digests, made)

    return run


SUITE = Suite(
    technique="io.replayable_body",
    variants=(
        Variant("stream only", _with(OneShotBody)),
        Variant("hold small ones", _with(lambda source: ReplayableBody(source, limit=LIMIT))),
    ),
    datasets={
        "small": lambda: _uploads(40),
        "medium": lambda: _uploads(400),
        "large": lambda: _uploads(1_200),
    },
    equivalent=lambda expected, result: expected.digests == result.digests,
    observe=lambda result: {
        "uploads": len(result.digests),
        "sources_made": result.sources_made,
    },
    notes="sources_made above uploads is work done twice, or lost where it cannot be repeated",
)
