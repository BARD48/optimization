"""Tell native libraries how many threads they may start, before they are loaded.

Numerical libraries start one thread for each core, in every process. Eight worker processes on
eight cores make sixty-four threads that take the cores from each other. The libraries read their
number from the environment once, when they are loaded. So it has to be there in time.
"""

from __future__ import annotations

import math
import os
import sys
import warnings
from collections.abc import Iterator, Mapping, MutableMapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

GENERAL = "OMP_NUM_THREADS"
#: These libraries look at the general variable if their own is missing.
FOLLOWERS = (
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)
OTHERS = ("VECLIB_MAXIMUM_THREADS", "RAYON_NUM_THREADS")

#: Modules that load such a library. Once they are imported, the environment is no longer read.
LIBRARIES = ("numpy", "scipy", "sklearn", "torch", "numexpr", "cv2", "faiss", "polars")


@dataclass(frozen=True)
class ThreadCaps:
    """What :func:`thread_caps` did."""

    threads: int
    #: Variables that were set here.
    applied: tuple[str, ...]
    #: Variables that were there before, with their values. They were not touched.
    kept: Mapping[str, str]
    #: Libraries that had been imported before, so that nothing changes for them.
    too_late: tuple[str, ...]


def usable_cores(*, cgroup: Path = Path("/sys/fs/cgroup")) -> int:
    """How many cores this process may use: its affinity and, in a Linux container, its quota.

    A quota of 2.5 cores counts as 3. Never less than 1.
    """
    if hasattr(os, "process_cpu_count"):  # Python 3.13
        cores = os.process_cpu_count() or 1
    elif hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count() or 1
    quota = _quota(cgroup)
    return max(1, cores if quota is None else min(cores, math.ceil(quota)))


def _quota(cgroup: Path) -> float | None:
    """Cores a control group allows, from the files of version 2 or 1; ``None`` for no limit."""
    try:
        limit, period = (cgroup / "cpu.max").read_text("ascii").split()
    except (OSError, ValueError):
        try:
            limit = (cgroup / "cpu" / "cpu.cfs_quota_us").read_text("ascii")
            period = (cgroup / "cpu" / "cpu.cfs_period_us").read_text("ascii")
        except (OSError, ValueError):
            return None
    try:
        quota = int(limit) / int(period)
    except (ValueError, ZeroDivisionError):  # "max"
        return None
    return quota if quota > 0 else None  # version 1 writes -1 for no limit


def _missing(environment: Mapping[str, str]) -> list[str]:
    """The variables to set. If the user chose the general one, it speaks for its followers."""
    names = OTHERS if GENERAL in environment else (GENERAL, *FOLLOWERS, *OTHERS)
    return [name for name in names if name not in environment]


def _share(processes: int, cores: int | None) -> int:
    if processes < 1 or (cores is not None and cores < 1):
        raise ValueError("processes and cores must be at least 1")
    return max(1, (usable_cores() if cores is None else cores) // processes)


def child_environment(
    processes: int, *, cores: int | None = None, base: Mapping[str, str] | None = None
) -> dict[str, str]:
    """An environment for one of ``processes`` child processes that share the cores.

    It is a copy of ``base`` (default: ``os.environ``) in which the missing variables are set to the
    child's share, at least 1. A value that is there already stays. This is the reliable way: a new
    process has not loaded anything yet.
    """
    threads = _share(processes, cores)
    environment = dict(os.environ if base is None else base)
    return environment | dict.fromkeys(_missing(environment), str(threads))


@contextmanager
def thread_caps(
    processes: int = 1,
    *,
    cores: int | None = None,
    environ: MutableMapping[str, str] | None = None,
    libraries: Sequence[str] = LIBRARIES,
) -> Iterator[ThreadCaps]:
    """Set the variables for this process while the block runs. Import the libraries inside it.

    Use it also around the start of a process pool: children inherit the environment. At the end,
    the variables that were set here are removed, unless somebody else has changed them since.

    A library that is in ``sys.modules`` already does not read the environment again. That is
    reported in ``too_late`` and by a ``RuntimeWarning``. The environment belongs to the whole
    process: do this at its start, before other threads run.
    """
    environ = os.environ if environ is None else environ
    threads = _share(processes, cores)
    too_late = tuple(name for name in libraries if name in sys.modules)
    if too_late:
        warnings.warn(
            f"loaded before their threads could be limited: {', '.join(too_late)}",
            RuntimeWarning,
            stacklevel=3,
        )
    kept = {name: environ[name] for name in (GENERAL, *FOLLOWERS, *OTHERS) if name in environ}
    applied = tuple(_missing(environ))
    value = str(threads)
    for name in applied:
        environ[name] = value
    try:
        yield ThreadCaps(threads, applied, kept, too_late)
    finally:
        for name in applied:
            if environ.get(name) == value:
                del environ[name]
