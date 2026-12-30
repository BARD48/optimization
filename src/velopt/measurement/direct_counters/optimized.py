"""Read the counters of all objects straight from their files, in one pass.

Kernels and many services publish counters as small text files, one folder for each process group,
device or queue. Tools and management interfaces read the same files, but with a process or a large
document for each object. A monitor that asks them every few seconds becomes part of the load that
it reports. Opening the few files that matter costs next to nothing.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

#: A longer file is no counter file.
_LONGEST = 65_536
_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)


@dataclass(frozen=True)
class CounterSample:
    """The counters of all objects at one time. What could not be read is missing, never 0."""

    at: float
    #: object -> counter -> value. A counter is ``file``, or ``file:key`` for a file with keys.
    objects: dict[str, dict[str, int]]
    #: (object, file) whose content is not known in this sample.
    unknown: frozenset[tuple[str, str]]
    files: int  #: how many files were read or tried
    seconds: float  #: what taking the sample cost


class CounterFiles:
    """Reads ``files`` in every folder directly below ``root``; each folder is one object.

    A file holds one whole number, or lines of a key and a whole number. Its last line must be
    complete. Anything else (half-written, unreadable, missing, too long, not a number) is unknown
    in this sample, and only that file. Objects may come and go at any time; one that vanishes
    while it is read is left out. Symbolic links to folders are not followed.

    Holds no state between samples; several threads may call :meth:`sample`.
    """

    def __init__(
        self,
        root: str | os.PathLike[str],
        files: Sequence[str],
        *,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        if isinstance(files, str) or not files or not all(files):
            raise ValueError("files must name at least one file")
        self._root = os.fspath(root)
        self._files = tuple(dict.fromkeys(files))
        self._clock = clock

    def sample(self) -> CounterSample:
        """Read everything once. Raises ``OSError`` only if ``root`` itself cannot be listed."""
        start = self._clock()
        with os.scandir(self._root) as entries:
            folders = [entry.name for entry in entries if entry.is_dir(follow_symlinks=False)]
        objects: dict[str, dict[str, int]] = {}
        unknown: set[tuple[str, str]] = set()
        for name in sorted(folders):
            folder = os.path.join(self._root, name)
            values: dict[str, int] = {}
            failed = []
            for file in self._files:
                found = _read(os.path.join(folder, file), file)
                if found is None:
                    failed.append((name, file))
                else:
                    values.update(found)
            if failed and not os.path.isdir(folder):
                continue
            objects[name] = values
            unknown.update(failed)
        return CounterSample(
            at=start,
            objects=objects,
            unknown=frozenset(unknown),
            files=len(folders) * len(self._files),
            seconds=self._clock() - start,
        )


def _read(path: str, file: str) -> dict[str, int] | None:
    try:
        handle = os.open(path, _FLAGS)
        try:
            data = os.read(handle, _LONGEST + 1)
        finally:
            os.close(handle)
    except OSError:
        return None
    if not data.endswith(b"\n") or len(data) > _LONGEST:
        return None
    if data[:-1].strip().isdigit():
        return {file: int(data)}
    values = {}
    for line in data.splitlines():
        key, _, number = line.strip().partition(b" ")
        number = number.strip()
        if not number.isdigit():
            return None
        values[f"{file}:{key.decode('utf-8', 'replace')}"] = int(number)
    return values


def counter_rates(
    before: CounterSample, after: CounterSample
) -> dict[str, dict[str, float | None]]:
    """How much each counter grew in a second, for the objects of ``after``.

    ``None`` means unknown: the object or counter is new, one of the two values is missing, or the
    counter is smaller than before, because it was reset or belongs to a new object of the same
    name. Only for counters that never fall by themselves, not for a level such as memory in use.
    """
    elapsed = after.at - before.at
    if not elapsed > 0:
        raise ValueError("the second sample must be later than the first")
    rates: dict[str, dict[str, float | None]] = {}
    for name, now in after.objects.items():
        earlier = before.objects.get(name, {})
        rates[name] = {
            counter: (now[counter] - earlier[counter]) / elapsed
            if counter in now and counter in earlier and now[counter] >= earlier[counter]
            else None
            for counter in {**now, **earlier}
        }
    return rates
