"""One health check: start the application, run a line of shell, or look at the file directly."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.heartbeat_file import baseline, is_alive, shell_check

HOUR = 3600.0
#: Ages in seconds; ``None`` is a file that does not exist.
Ages = list[float | None]


def _write(ages: Ages) -> list[Path]:
    folder = Path(tempfile.mkdtemp())
    paths = []
    for number, age in enumerate(ages):
        path = folder / f"{number}.beat"
        if age is not None:
            path.touch()
            moment = time.time() - age
            os.utime(path, (moment, moment))
        paths.append(path)
    return paths


def _delete(paths: list[Path]) -> None:
    shutil.rmtree(paths[0].parent)


def in_shell(path: Path) -> bool:
    command = shell_check(path.as_posix(), max_age=HOUR)
    return subprocess.run(["sh", "-c", command], capture_output=True, check=False).returncode == 0


def no_shell() -> str | None:
    """Why the line of shell cannot run here, or ``None``."""
    if shutil.which("sh") is None:
        return "there is no POSIX shell"
    here = shell_check(Path(tempfile.gettempdir()).as_posix(), max_age=1e10)
    done = subprocess.run(["sh", "-c", here], capture_output=True, check=False)
    return None if done.returncode == 0 else "stat -c %Y does not work here"


def _all(check: Callable[[Path], bool]) -> Callable[[list[Path]], list[bool]]:
    return lambda paths: [check(path) for path in paths]


SUITE = Suite(
    technique="reliability.heartbeat_file",
    variants=(
        Variant(
            "start the application",
            _all(lambda path: baseline.is_alive(path, max_age=HOUR)),
            setup=_write,
            teardown=_delete,
        ),
        Variant(
            "look at the file",
            _all(lambda path: is_alive(path, max_age=HOUR)),
            setup=_write,
            teardown=_delete,
        ),
        Variant(
            "line of shell", _all(in_shell), setup=_write, teardown=_delete, unavailable=no_shell
        ),
    ),
    datasets={
        "small": lambda: [0.0],
        "medium": lambda: [0.0, None],
        "large": lambda: [0.0, 2 * HOUR, None, -HOUR],
    },
    notes="a health check runs the shell line; looking directly is for a program that watches",
)
