"""Read what the operating system says this process holds, and say what it does not say.

Resident memory (RSS) counts a page shared by ten processes ten times. Proportional memory (PSS)
divides it, and private memory leaves it out. Only Linux reports the last two, so they are
``None`` elsewhere: a missing figure must never look like a zero.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MemorySnapshot:
    """Bytes held by one process. ``None`` means that this system does not report the figure."""

    rss: int | None
    peak_rss: int | None
    pss: int | None = None
    private: int | None = None
    swap: int | None = None


def _parse_kib(text: str, names: Iterable[str]) -> dict[str, int]:
    """Add up the ``Name:   123 kB`` lines of a /proc file, in bytes."""
    wanted = set(names)
    found: dict[str, int] = {}
    for line in text.splitlines():
        name, separator, rest = line.partition(":")
        if separator and name in wanted:
            found[name] = found.get(name, 0) + int(rest.split()[0]) * 1024
    return found


def parse_linux(status: str, smaps_rollup: str | None) -> MemorySnapshot:
    """Build a snapshot from the text of ``/proc/<pid>/status`` and ``smaps_rollup``."""
    general = _parse_kib(status, ("VmRSS", "VmHWM", "VmSwap"))
    rss, peak, swap = general.get("VmRSS"), general.get("VmHWM"), general.get("VmSwap")
    if smaps_rollup is None:
        return MemorySnapshot(rss=rss, peak_rss=peak, swap=swap)
    shares = _parse_kib(smaps_rollup, ("Pss", "Private_Clean", "Private_Dirty"))
    private = None
    if "Private_Clean" in shares or "Private_Dirty" in shares:
        private = shares.get("Private_Clean", 0) + shares.get("Private_Dirty", 0)
    return MemorySnapshot(rss=rss, peak_rss=peak, pss=shares.get("Pss"), private=private, swap=swap)


def _linux(pid: int | None) -> MemorySnapshot:
    root = Path("/proc") / ("self" if pid is None else str(pid))
    status = (root / "status").read_text()
    try:
        rollup: str | None = (root / "smaps_rollup").read_text()
    except OSError:  # an old kernel, or another user's process
        rollup = None
    return parse_linux(status, rollup)


def _windows() -> MemorySnapshot:
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = (
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        )

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    ask = kernel.K32GetProcessMemoryInfo
    ask.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    ask.restype = wintypes.BOOL
    counters = Counters(cb=ctypes.sizeof(Counters))
    if not ask(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]
    return MemorySnapshot(rss=counters.WorkingSetSize, peak_rss=counters.PeakWorkingSetSize)


def _posix() -> MemorySnapshot:
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # type: ignore[attr-defined]
    # macOS counts in bytes, the others in KiB. Neither says what is resident right now.
    return MemorySnapshot(rss=None, peak_rss=peak if sys.platform == "darwin" else peak * 1024)


def process_memory(pid: int | None = None) -> MemorySnapshot:
    """Return the memory of this process, or on Linux of another one the caller may read."""
    if sys.platform.startswith("linux"):
        return _linux(pid)
    if pid is not None:
        raise NotImplementedError("another process can only be read on Linux")
    return _windows() if sys.platform == "win32" else _posix()


def total(snapshots: Iterable[MemorySnapshot]) -> int | None:
    """Memory of a group of processes: the sum of PSS, or ``None`` when one of them has none.

    Adding RSS instead would count every shared page once per process, so it is refused.
    """
    parts = [snapshot.pss for snapshot in snapshots]
    if any(part is None for part in parts):
        return None
    return sum(part for part in parts if part is not None)
