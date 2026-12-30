"""Replays a log from the last checkpoint, one block at a time.

A process that loads its whole backlog after a restart can run out of memory before it has saved
any progress. It is started again, with a longer backlog, and never gets out. With small blocks and
a checkpoint after each one, memory is bounded and every block that was finished stays finished.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TypeVar

T = TypeVar("T")


class ReplayError(ValueError):
    """The log or the checkpoint breaks its contract; going on could skip or repeat for ever."""


class Checkpoint(Protocol):
    """Where the position of the last finished entry is kept. ``load`` gives 0 at first."""

    def load(self) -> int: ...

    def save(self, position: int) -> None: ...


@dataclass(frozen=True, slots=True)
class ReplayReport:
    applied: int
    blocks: int
    #: The most entries that were held at once.
    largest_block: int
    #: Position of the last entry that is finished.
    position: int


def replay(
    read: Callable[[int, int], Sequence[tuple[int, T]]],
    apply: Callable[[list[T]], object],
    checkpoint: Checkpoint,
    *,
    block_size: int = 500,
) -> ReplayReport:
    """Apply everything after the checkpoint and return when ``read`` finds nothing more.

    ``read(after, limit)`` returns at most ``limit`` entries as ``(position, entry)``, those with
    the lowest positions above ``after``, in rising order. ``apply`` gets the entries of one block.
    The checkpoint is saved after ``apply`` has returned.

    **At least once**: when the process ends at any moment, no entry is lost, and the entries of at
    most one block are applied again by the next call. ``apply`` must therefore be safe to repeat,
    or save the position itself in the same transaction as its effects. Errors of ``read``,
    ``apply`` and ``save`` go to the caller; the checkpoint then still points before that block.

    Raises :class:`ReplayError` if ``read`` returns too many entries or positions that do not rise.
    One replay at a time for each checkpoint.
    """
    if block_size < 1:
        raise ValueError("block_size must be at least 1")
    position = checkpoint.load()
    applied = blocks = largest = 0
    while block := read(position, block_size):
        if len(block) > block_size:
            raise ReplayError(f"asked for {block_size} entries, got {len(block)}")
        last = position
        for number, _ in block:
            if number <= last:
                raise ReplayError(f"position {number} does not come after {last}")
            last = number
        apply([entry for _, entry in block])
        checkpoint.save(last)
        position = last
        applied += len(block)
        blocks += 1
        largest = max(largest, len(block))
    return ReplayReport(applied, blocks, largest, position)


class FileCheckpoint:
    """A checkpoint in a small file, replaced as a whole so that it is never half written."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self._path = Path(path)

    def load(self) -> int:
        """The saved position, 0 if there is no file. A damaged file raises :class:`ReplayError`."""
        try:
            text = self._path.read_text("ascii", errors="replace")
        except FileNotFoundError:
            return 0
        if not text.strip().isdecimal():
            raise ReplayError(f"{self._path.name} holds no position")
        return int(text)

    def save(self, position: int) -> None:
        handle, temporary = tempfile.mkstemp(dir=self._path.parent, prefix=self._path.name)
        try:
            with os.fdopen(handle, "w", encoding="ascii") as file:
                file.write(f"{position}\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self._path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
            raise
