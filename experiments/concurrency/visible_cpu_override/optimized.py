"""Tells the runtimes of a child process how many processors to believe in.

Runtimes size their thread pools by the number of processors they see. In a container that may use
two of a machine's sixty-four, many still see all sixty-four and start threads for them. Each
runtime can be told otherwise by a variable of its own.
"""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from pathlib import Path

#: One variable for each family of runtimes: Python (3.13 and later), OpenMP and the libraries for
#: arrays that are built on it, Go, and two thread pools that are common in Rust.
VARIABLES = (
    "PYTHON_CPU_COUNT",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "GOMAXPROCS",
    "RAYON_NUM_THREADS",
    "TOKIO_WORKER_THREADS",
)


def processor_quota(root: str | os.PathLike[str] = "/sys/fs/cgroup") -> float | None:
    """How many processors' worth of time this container may use on Linux.

    Reads the control group, version 2 or 1. ``None``: no limit, not Linux, or not readable.
    """
    folder = Path(root)
    try:
        quota, period = (folder / "cpu.max").read_text().split()
    except (OSError, ValueError):
        try:
            quota = (folder / "cpu" / "cpu.cfs_quota_us").read_text()
            period = (folder / "cpu" / "cpu.cfs_period_us").read_text()
        except OSError:
            return None
    try:
        share = float(quota) / float(period)  # version 2 writes "max" for no limit
    except (ValueError, ZeroDivisionError):
        return None
    return share if share > 0 else None  # version 1 writes -1 for no limit


def override_visible_cpus(
    count: int | None = None, environment: Mapping[str, str] | None = None
) -> dict[str, str]:
    """The environment for a child process that should act as if it had ``count`` processors.

    Without ``count``, the quota of this container is rounded up; without a quota nothing is
    changed. Variables that are set already win, because somebody chose them. ``environment`` is
    that of this process if not given; neither is changed. Runtimes read these variables once, when
    they start, so this does nothing for the running process.
    """
    result = dict(os.environ if environment is None else environment)
    if count is None:
        quota = processor_quota()
        if quota is None:
            return result
        count = math.ceil(quota)
    if count < 1:
        raise ValueError("count must be at least 1")
    for name in VARIABLES:
        result.setdefault(name, str(count))
    return result
