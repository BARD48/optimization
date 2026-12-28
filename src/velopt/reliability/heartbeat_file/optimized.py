"""A liveness check that costs one look at a file.

The loop that has to be alive touches a file in each round. The checker compares the age of that
file with a limit. It needs neither the application nor an interpreter: a line of shell will do.
"""

from __future__ import annotations

import os
import shlex
import time
from collections.abc import Callable

#: How often a loop should beat, and the age at which a checker gives it up, in seconds. Writer and
#: checkers take both from here, so that one cannot be changed without the other being looked at.
BEAT_EVERY = 10.0
MAX_AGE = 30.0

#: Clocks may be set back a little. A file from further in the future proves nothing.
TOLERANCE = 5.0


def beat(path: str | os.PathLike[str]) -> None:
    """Set the time of the file to now; create it if it is missing.

    Call this from inside the loop that is to be watched, never from a thread or task of its own:
    that one would go on beating while the loop hangs. Content that is there is kept. Raises
    ``OSError`` if the folder is missing or not writable. Safe for threads and processes.
    """
    try:
        os.utime(path)
    except FileNotFoundError:
        with open(path, "ab"):  # creates, and does not empty what somebody else just created
            os.utime(path)


def is_alive(
    path: str | os.PathLike[str],
    *,
    max_age: float = MAX_AGE,
    tolerance: float = TOLERANCE,
    clock: Callable[[], float] = time.time,
) -> bool:
    """Whether the last beat is at most ``max_age`` seconds old.

    ``False`` as well if the file is missing or unreadable, or if its time lies more than
    ``tolerance`` seconds in the future: otherwise a loop that died before the clock was set back
    would look alive for a long time.
    """
    try:
        age = clock() - os.stat(path).st_mtime
    except OSError:
        return False
    return -tolerance <= age <= max_age


def shell_check(path: str, *, max_age: float = MAX_AGE, tolerance: float = TOLERANCE) -> str:
    """The same check as one line of POSIX shell, which succeeds if the loop is alive.

    It needs ``date +%s`` and ``stat -c %Y``, as GNU and BusyBox have them, and works in whole
    seconds.
    """
    if max_age < 1 or tolerance < 0:
        raise ValueError("max_age must be at least 1 s and tolerance not negative")
    return (
        f"at=$(stat -c %Y {shlex.quote(path)}) && age=$(( $(date +%s) - at ))"
        f' && [ "$age" -ge {-int(tolerance)} ] && [ "$age" -le {int(max_age)} ]'
    )
