"""Gives every periodic job its own place in the period, without storing or agreeing on anything.

Jobs that all start at the full hour make a peak each hour. The place of a job is taken from a hash
of its name: the same on every machine and after every restart, and spread evenly over many jobs.
"""

from __future__ import annotations

import hashlib
import math


def spread_offset(identity: str, period: int, *, salt: str = "") -> int:
    """A fixed whole number from 0 to ``period - 1`` for this name.

    The unit is up to the caller: seconds, milliseconds. The same name keeps its relative place when
    the period changes. Another ``salt`` gives an unrelated place, so that two kinds of work for
    the same names do not meet.
    """
    if period < 1:
        raise ValueError("period must be at least 1")
    data = f"{len(salt)}:{salt}{identity}".encode("utf-8", "surrogatepass")
    place = int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big")
    return (place * period) >> 64  # a share of the period; ``%`` would favour small numbers


def next_run(identity: str, period: int, now: float, *, salt: str = "") -> int:
    """The first time after ``now`` at which this job is due.

    Due times are ``offset + k * period`` on the time scale of ``now``, usually seconds since the
    epoch. The answer depends on the arguments alone, is always later than ``now`` and at most one
    ``period`` away. After a run, call it again with the time of that run.
    """
    offset = spread_offset(identity, period, salt=salt)
    periods = (math.floor(now) - offset) // period + 1
    return offset + periods * period
