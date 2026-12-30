"""Mark measurements that were taken under conditions in which they mean nothing.

A backup that starts in the middle of a run, a file that was edited meanwhile, a disk that fills up,
a clock that is set: each spoils a result without any trace in it. Two readings of the machine, one
before and one after the run, are enough to notice, and to write down why a result is not to be
used. What a system does not report is listed as unknown instead of being taken for good.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

#: Below this length the coarse processor clocks of a system cannot give a share.
SHORTEST = 0.2


@dataclass(frozen=True)
class MachineReading:
    """One look at the machine. ``None``: this system does not report it, or nobody asked for it.

    ``all_cpu`` and ``own_cpu`` are processor seconds since some moment, used by everybody and by
    this process with the children it has waited for.
    """

    monotonic: float
    wall: float
    own_cpu: float
    all_cpu: float | None
    cpus: int
    free_disk: int | None
    digest: str | None = None


@dataclass(frozen=True)
class GateResult:
    """``valid`` is false if there is any reason against the run. ``unknown`` was not checked."""

    valid: bool
    reasons: tuple[str, ...]
    unknown: tuple[str, ...]
    foreign_cpu: float | None


def parse_proc_stat(text: str, ticks_per_second: int) -> float | None:
    """Busy processor seconds from the text of Linux's ``/proc/stat``; ``None`` without them."""
    for line in text.splitlines():
        name, *fields = line.split()
        if name == "cpu" and len(fields) >= 7:
            user, nice, system, _idle, _iowait, irq, softirq, *rest = map(int, fields)
            stolen = rest[0] if rest else 0  # guest time, the last fields, is part of user time
            return (user + nice + system + irq + softirq + stolen) / ticks_per_second
    return None


def _all_cpu() -> float | None:
    if sys.platform.startswith("linux"):
        try:
            return parse_proc_stat(Path("/proc/stat").read_text(), os.sysconf("SC_CLK_TCK"))
        except OSError:
            return None
    if sys.platform == "win32":
        import ctypes

        idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
        ask = ctypes.WinDLL("kernel32").GetSystemTimes
        if ask(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return (kernel.value + user.value - idle.value) / 1e7  # kernel time includes idle
    return None


def _digest(files: Iterable[str | os.PathLike[str]]) -> str | None:
    paths = sorted(os.fspath(file) for file in files)
    if not paths:
        return None
    total = hashlib.sha256()
    for path in paths:
        try:
            content = hashlib.sha256(Path(path).read_bytes()).digest()
        except FileNotFoundError:
            content = b"missing"
        total.update(path.encode() + b"\0" + content)
    return total.hexdigest()


def read_machine(
    files: Iterable[str | os.PathLike[str]] = (), folder: str | os.PathLike[str] = "."
) -> MachineReading:
    """Read this machine now. ``files`` make up the version under test."""
    try:
        free: int | None = shutil.disk_usage(folder).free
    except OSError:
        free = None
    times = os.times()
    return MachineReading(
        monotonic=time.monotonic(),
        wall=time.time(),
        own_cpu=time.process_time() + times.children_user + times.children_system,
        all_cpu=_all_cpu(),
        cpus=os.cpu_count() or 1,
        free_disk=free,
        digest=_digest(files),
    )


class RunConditions:
    """``with RunConditions() as conditions: ...``, then look at ``conditions.result``.

    ``max_foreign_cpu`` is the share of all processors that others may use during the run.
    ``max_clock_step`` is how far, in seconds, the wall clock may move against the steady one.
    ``read`` takes a reading; by default :func:`read_machine` with ``files`` and ``folder``.
    Nothing is raised for a bad run: ``result`` is set also when the block fails.
    """

    def __init__(
        self,
        *,
        max_foreign_cpu: float = 0.1,
        min_free_disk: int = 1 << 30,
        max_clock_step: float = 1.0,
        files: Iterable[str | os.PathLike[str]] = (),
        folder: str | os.PathLike[str] = ".",
        read: Callable[[], MachineReading] | None = None,
    ) -> None:
        if not 0 <= max_foreign_cpu <= 1 or min_free_disk < 0 or max_clock_step <= 0:
            raise ValueError("the limits must be a share, a size and a time, none of them negative")
        self._foreign, self._disk, self._step = max_foreign_cpu, min_free_disk, max_clock_step
        watched = tuple(files)
        self._read = read or (lambda: read_machine(watched, folder))
        self._before: MachineReading | None = None
        self.result: GateResult | None = None

    def judge(self, before: MachineReading, after: MachineReading) -> GateResult:
        """Compare two readings with the limits."""
        reasons, unknown = [], []
        seconds = after.monotonic - before.monotonic
        share = None
        if before.all_cpu is None or after.all_cpu is None:
            unknown.append("foreign CPU: not reported by this system")
        elif seconds < SHORTEST:
            unknown.append(f"foreign CPU: a run of {seconds:.2f} s is too short to tell")
        else:
            others = (after.all_cpu - before.all_cpu) - (after.own_cpu - before.own_cpu)
            share = max(0.0, others / (seconds * after.cpus))
            if share > self._foreign:
                reasons.append(
                    f"others used {share:.0%} of the processors, {self._foreign:.0%} is allowed"
                )
        free = [reading.free_disk for reading in (before, after) if reading.free_disk is not None]
        if len(free) < 2:
            unknown.append("free disk: not reported")
        elif min(free) < self._disk:
            reasons.append(f"only {min(free) >> 20} MiB of disk were free")
        moved = (after.wall - before.wall) - seconds
        if abs(moved) > self._step:
            reasons.append(f"the wall clock moved by {moved:+.1f} s: set, or the machine slept")
        if before.digest != after.digest:
            reasons.append("the files under test changed during the run")
        return GateResult(not reasons, tuple(reasons), tuple(unknown), share)

    def __enter__(self) -> RunConditions:
        self.result = None
        self._before = self._read()
        return self

    def __exit__(self, *error: object) -> None:
        if self._before is not None:
            self.result = self.judge(self._before, self._read())
