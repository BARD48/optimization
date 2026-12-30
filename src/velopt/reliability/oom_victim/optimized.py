"""Let the system stop the replaceable child, not the service, when memory runs out.

Linux picks a process by how much memory it uses and by a mark between -1000 and 1000 that shifts
its place in the line. A process may raise its own mark without any right. So a heavy child puts
itself first in line, and the parent treats its death as something to repeat, a few times.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

#: Where Linux keeps the mark of the process that opens the file.
MARK_FILE = "/proc/self/oom_score_adj"

_SHELL = "/bin/sh"
#: The shell raises its own mark, never lowers it, and then becomes the program. Its built-in
#: commands open the file themselves, so "self" is the process that the program will run in.
_RAISE_AND_RUN = (
    '{ read -r mark < "$1" && [ "$mark" -lt "$0" ] && echo "$0" > "$1"; } 2>/dev/null;'
    ' shift; exec "$@"'
)


class ExpendableLost(Exception):
    """The child was killed in every attempt."""


def prefer_as_victim(score: int = 500, *, path: str | os.PathLike[str] = MARK_FILE) -> bool:
    """Raise this process's own mark to ``score`` (1 to 1000); ``True`` if it stands at least there.

    Call it first thing in a worker process, never in the service itself. It holds for the whole
    process and for every child it starts from now on. A higher mark is left alone. An ordinary
    process cannot take a raised mark back.

    ``False`` means that this system has no such mark or does not let it be changed.
    """
    _check(score)
    file = Path(path)
    try:
        if int(file.read_text("ascii")) < score:
            file.write_text(str(score), "ascii")
        return int(file.read_text("ascii")) >= score
    except (OSError, ValueError):
        return False


def spawn_expendable(
    command: Sequence[str],
    *,
    score: int = 500,
    path: str | os.PathLike[str] = MARK_FILE,
    **options: Any,
) -> tuple[subprocess.Popen[bytes], bool]:
    """Start a program that is first in line; also returns whether it could be marked.

    The mark is set before the program begins, so everything it starts has it too. On a system
    without the mark the program is started as usual and the second value is ``False``.

    ``options`` go to ``subprocess.Popen``, except ``shell`` and ``executable``. ``OSError`` is
    raised if there is no such program.
    """
    _check(score)
    if not command:
        raise ValueError("a command is needed")
    if {"shell", "executable"} & options.keys():
        raise ValueError("shell and executable cannot be used here")
    program = list(command)
    marked = False
    with contextlib.suppress(OSError, ValueError):
        int(Path(path).read_text("ascii"))
        marked = os.access(path, os.W_OK) and os.path.exists(_SHELL)
    if marked:
        environment = options.get("env") or os.environ
        found = shutil.which(program[0], path=environment.get("PATH"))
        if found is None:
            raise FileNotFoundError(f"there is no program {program[0]!r}")
        program = [_SHELL, "-c", _RAISE_AND_RUN, str(score), os.fspath(path), found, *program[1:]]
    return subprocess.Popen(program, **options), marked


def was_killed(code: int) -> bool:
    """Whether a return code means signal 9, seen directly or through a shell."""
    return code in (-9, 128 + 9)


def _wait_longer(attempt: int) -> None:
    time.sleep(attempt)


def run_expendable(
    command: Sequence[str],
    *,
    attempts: int = 2,
    score: int = 500,
    stdin: bytes = b"",
    timeout: float | None = None,
    before_retry: Callable[[int], object] = _wait_longer,
) -> subprocess.CompletedProcess[bytes]:
    """Run a program that may be sacrificed, and start it again if it was.

    Returns as soon as an attempt ends in any other way than by signal 9; look at ``returncode``,
    an error of the program is not repeated. After ``attempts`` losses :class:`ExpendableLost` is
    raised. The program must be repeatable: it can die at any point.

    ``before_retry(n)`` is called after the n-th loss. The default waits n seconds, since whatever
    used up the memory is probably still there. ``timeout`` holds for each attempt; after it the
    child is killed and ``subprocess.TimeoutExpired`` raised, which is not a loss.

    Blocks; use ``asyncio.to_thread`` in a coroutine. The output is held in memory.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    pipe = subprocess.PIPE
    for attempt in range(1, attempts + 1):
        process, _ = spawn_expendable(command, score=score, stdin=pipe, stdout=pipe, stderr=pipe)
        with process:
            try:
                output, errors = process.communicate(stdin, timeout)
            except BaseException:
                process.kill()
                raise
        if not was_killed(process.returncode):
            return subprocess.CompletedProcess(command, process.returncode, output, errors)
        if attempt < attempts:
            before_retry(attempt)
    raise ExpendableLost(f"killed in all of {attempts} attempts")


def _check(score: int) -> None:
    if not 1 <= score <= 1000:
        raise ValueError("score must be between 1 and 1000")
