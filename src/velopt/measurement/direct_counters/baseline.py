"""The usual way: ask for one object after the other, through something that knows everything.

``by_query`` stands for a management interface inside of the process: it answers with a complete
JSON document of one object. ``by_process`` starts a tool for each object, as a script does that
calls a command line program.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from velopt.measurement.direct_counters import tool
from velopt.measurement.direct_counters.optimized import CounterSample


def _collect(
    root: Path, files: Sequence[str], ask: Callable[[Path], str], clock: Callable[[], float]
) -> CounterSample:
    start = clock()
    objects: dict[str, dict[str, int]] = {}
    unknown, read = set(), 0
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        answer: dict[str, tool.Content] = json.loads(ask(folder))["files"]
        read += len(answer)
        values = objects[folder.name] = {}
        for file in files:
            content = answer.get(file)
            if content is None:
                unknown.add((folder.name, file))
            elif isinstance(content, int):
                values[file] = content
            else:
                values.update({f"{file}:{key}": value for key, value in content.items()})
    return CounterSample(start, objects, frozenset(unknown), read, clock() - start)


def by_query(
    root: Path, files: Sequence[str], *, clock: Callable[[], float] = time.perf_counter
) -> CounterSample:
    """One question to an interface in this process for each object."""
    return _collect(root, files, tool.describe, clock)


def by_process(
    root: Path, files: Sequence[str], *, clock: Callable[[], float] = time.perf_counter
) -> CounterSample:
    """One child process for each object."""

    def ask(folder: Path) -> str:
        command = [sys.executable, "-I", tool.__file__, str(folder)]
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=True)
        return done.stdout

    return _collect(root, files, ask, clock)
