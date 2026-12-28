"""Children of which every second one is killed once, as if memory had run out."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.oom_victim.baseline import run_child
from velopt.reliability.oom_victim.optimized import run_expendable, spawn_expendable

_CHILD = """
import os, signal, sys
if sys.argv[1]:
    try:
        open(sys.argv[1], "x").close()
    except FileExistsError:
        pass
    else:
        if hasattr(signal, "SIGKILL"):
            os.kill(os.getpid(), signal.SIGKILL)
        os._exit(137)
print(sum(map(int, sys.stdin.read().split())))
"""


@dataclass(frozen=True)
class Outcome:
    results: list[bytes | None]
    marked: bool


def _run(count: int, run: Callable[[list[str], bytes], bytes | None], marked: bool) -> Outcome:
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for number in range(count):
            killed_once = "" if number % 2 else str(Path(folder) / str(number))
            command = [sys.executable, "-I", "-S", "-c", _CHILD, killed_once]
            results.append(run(command, b"%d 1" % number))
    return Outcome(results, marked)


def _plain(count: int) -> Outcome:
    def run(command: list[str], stdin: bytes) -> bytes | None:
        try:
            return run_child(command, stdin=stdin)
        except subprocess.CalledProcessError:
            return None

    return _run(count, run, False)


def _with_mark(count: int) -> tuple[int, bool]:
    """Find out, outside the timed part, whether a child can be marked on this system."""
    process, marked = spawn_expendable([sys.executable, "-I", "-S", "-c", ""])
    process.wait()
    return count, marked


def _expendable(prepared: tuple[int, bool]) -> Outcome:
    def run(command: list[str], stdin: bytes) -> bytes | None:
        return run_expendable(command, stdin=stdin, before_retry=lambda attempt: None).stdout

    count, marked = prepared
    return _run(count, run, marked)


SUITE = Suite(
    technique="reliability.oom_victim",
    variants=(
        Variant("plain child", _plain),
        Variant("expendable child", _expendable, setup=_with_mark),
    ),
    datasets={"small": lambda: 1, "medium": lambda: 4, "large": lambda: 8},
    # Whatever the plain way finished must be finished with the same result.
    equivalent=lambda expected, result: all(
        a is None or a == b for a, b in zip(expected.results, result.results, strict=True)
    ),
    observe=lambda outcome: {
        "jobs": len(outcome.results),
        "finished": sum(result is not None for result in outcome.results),
        "first_in_line": outcome.marked,
    },
    time_is_secondary=True,
    notes="kills are simulated; first_in_line is 1 only on Linux; the time is that of processes",
)
