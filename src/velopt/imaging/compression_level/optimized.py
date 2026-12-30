"""Pick a compression level by trying a few on a sample.

A higher level always costs more time, but what it saves depends on the picture: text repeats
itself, camera noise does not. So a few rows are compressed at each level, and a stronger level
wins only if every extra second saves enough bytes. Pixels never change: all levels are lossless.
"""

from __future__ import annotations

import time
import zlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Trial:
    """What one level made of the sample, and the seconds it took."""

    level: int
    size: int
    seconds: float


def pick_level(trials: Iterable[Trial], *, worth: float = 1_000_000) -> int:
    """Return the level with the best balance. A pure function of its arguments.

    ``worth`` is the number of bytes one second must save. A second is therefore charged like
    ``worth`` bytes, and the level with the smallest total wins; between equals, the lower one.
    """
    if worth <= 0:
        raise ValueError("worth must be positive")
    known = sorted(trials, key=lambda trial: trial.level)
    if not known:
        raise ValueError("at least one trial is needed")
    return min(known, key=lambda trial: trial.size + trial.seconds * worth).level


def sample_rows(
    pixels: bytes | bytearray | memoryview,
    row_bytes: int,
    height: int,
    *,
    stride: int | None = None,
    bands: int = 4,
    rows: int = 8,
) -> bytes:
    """Return ``bands`` groups of ``rows`` neighbouring rows, spread evenly from top to bottom.

    Neighbours stay together because zlib finds its matches in the rows just above. An image with
    fewer rows than that is returned whole. Padding (``stride`` beyond ``row_bytes``) is left out.
    """
    stride = row_bytes if stride is None else stride
    if row_bytes < 1 or height < 1 or bands < 1 or rows < 1 or stride < row_bytes:
        raise ValueError("sizes must be at least 1 and the stride no shorter than a row")
    view = memoryview(pixels).cast("B")
    if len(view) < stride * (height - 1) + row_bytes:
        raise ValueError(f"{len(view)} bytes are too few for {height} rows")
    if bands * rows >= height:
        chosen: list[int] = list(range(height))
    else:
        last = height - rows
        starts = [last * band // (bands - 1) for band in range(bands)] if bands > 1 else [last // 2]
        chosen = [start + offset for start in starts for offset in range(rows)]
    return b"".join(view[y * stride : y * stride + row_bytes] for y in chosen)


def choose_level(
    sample: bytes | bytearray | memoryview,
    *,
    levels: Sequence[int] = (1, 3, 6, 9),
    worth: float = 1_000_000,
    repeats: int = 2,
    timer: Callable[[], float] = time.perf_counter,
) -> int:
    """Compress ``sample`` at each of ``levels`` and return the one worth its time.

    Use one answer for a whole batch of similar pages: the trials cost time themselves. The answer
    rests on measured time, so it can differ between two runs when two levels are close; with an
    injected ``timer`` it is deterministic. The best of ``repeats`` runs counts.

    Raises ``ValueError`` for an empty sample, no levels, or a level outside 1 to 9.
    """
    if not levels or any(not 1 <= level <= 9 for level in levels):
        raise ValueError("levels must be between 1 and 9, and at least one")
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if len(sample) == 0:
        raise ValueError("the sample is empty")
    trials = []
    for level in levels:
        size, taken = 0, []
        for _ in range(repeats):
            start = timer()
            size = len(zlib.compress(sample, level))
            taken.append(timer() - start)
        trials.append(Trial(level, size, min(taken)))
    return pick_level(trials, worth=worth)
