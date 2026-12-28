"""Tell what the resident memory of a process consists of before calling its growth a leak.

Mapped files are resident too, but the system drops their pages when it needs room. Only private
memory that grows without end is a leak. Linux reports every kind. Windows and macOS report some
of them, and what a system does not say is ``None``: a missing figure must not look like a zero.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

_LINE = re.compile(r"^(\w+):[ \t]+(\d+) kB[ \t]*$", re.MULTILINE)
_KINDS = ("total", "heap", "mapped_files", "shared", "swapped")


@dataclass(frozen=True)
class MemoryKinds:
    """Bytes of one process by kind; ``None`` where the system does not say.

    ``total`` is what is in memory now: ``heap + mapped_files + shared + rest``. ``swapped`` is not
    part of it. ``heap`` is private memory without a file behind it: objects, buffers, stacks.
    ``basis`` is ``"proportional"`` when a page used by n processes counts as 1/n, and
    ``"resident"`` when it counts in full for each of them.
    """

    total: int | None
    heap: int | None
    mapped_files: int | None
    shared: int | None
    swapped: int | None
    basis: str

    @property
    def rest(self) -> int | None:
        """The part of ``total`` that no known kind explains, or ``None`` without a total."""
        if self.total is None:
            return None
        known = (self.heap or 0) + (self.mapped_files or 0) + (self.shared or 0)
        return max(0, self.total - known)

    def growth_since(self, before: MemoryKinds) -> dict[str, int | None]:
        """Bytes gained by each kind since ``before``; ``None`` where one of the two is unknown.

        Raises ``ValueError`` when the two were counted on a different basis.
        """
        if self.basis != before.basis:
            raise ValueError(f"cannot compare {self.basis} with {before.basis} figures")
        gained: dict[str, int | None] = {}
        for kind in _KINDS:
            old, new = getattr(before, kind), getattr(self, kind)
            gained[kind] = None if old is None or new is None else new - old
        return gained


def parse_memory_kinds(status: str, smaps_rollup: str | None) -> MemoryKinds:
    """Build the figures from the text of ``/proc/<pid>/status`` and ``smaps_rollup``.

    The second is preferred. Without it (``None``), or when an older kernel does not split it, the
    first is used. A line that is missing or has another form is unknown.
    """
    if smaps_rollup is not None:
        found = {name: int(kib) * 1024 for name, kib in _LINE.findall(smaps_rollup)}
        parts = [found.get(name) for name in ("Pss_Anon", "Pss_File", "Pss_Shmem")]
        if None not in parts:
            return _combine(parts, None, found.get("SwapPss"), "proportional")
    found = {name: int(kib) * 1024 for name, kib in _LINE.findall(status)}
    parts = [found.get(name) for name in ("RssAnon", "RssFile", "RssShmem")]
    return _combine(parts, found.get("VmRSS"), found.get("VmSwap"), "resident")


def _combine(
    parts: list[int | None], resident: int | None, swapped: int | None, basis: str
) -> MemoryKinds:
    known = [part for part in parts if part is not None]
    # The kernel rounds every line down on its own, so the sum is used where it can be formed.
    total = sum(known) if len(known) == len(parts) else resident
    return MemoryKinds(total, parts[0], parts[1], parts[2], swapped, basis)


def _linux(pid: int | None) -> MemoryKinds:
    root = Path("/proc") / ("self" if pid is None else str(pid))
    try:
        rollup: str | None = (root / "smaps_rollup").read_text()
    except OSError:  # an old kernel, or another user's process
        rollup = None
    return parse_memory_kinds((root / "status").read_text(), rollup)


def _windows() -> MemoryKinds:
    import ctypes
    from ctypes import wintypes

    names: tuple[str, ...] = ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage")
    names += ("QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage")
    names += ("PagefileUsage", "PeakPagefileUsage", "PrivateUsage", "PrivateWorkingSetSize")

    class Counters(ctypes.Structure):
        _fields_ = (
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            *((name, ctypes.c_size_t) for name in names),
            ("SharedCommitUsage", ctypes.c_uint64),
        )

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    ask = kernel.K32GetProcessMemoryInfo
    ask.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    ask.restype = wintypes.BOOL
    counters = Counters()
    # Older versions of Windows only accept the structure without its last three fields.
    for size in (ctypes.sizeof(Counters), Counters.PrivateUsage.offset):
        counters.cb = size
        if ask(kernel.GetCurrentProcess(), ctypes.byref(counters), size):
            heap = counters.PrivateWorkingSetSize if size == ctypes.sizeof(Counters) else None
            return MemoryKinds(counters.WorkingSetSize, heap, None, None, None, "resident")
    raise ctypes.WinError(ctypes.get_last_error())  # type: ignore[attr-defined]


def _macos() -> MemoryKinds:
    import ctypes

    names: tuple[str, ...] = (
        "resident_size",
        "resident_size_peak",
        "device",
        "device_peak",
        "internal",
    )
    names += ("internal_peak", "external", "external_peak", "reusable", "reusable_peak")
    names += ("volatile_pmap", "volatile_resident", "volatile_virtual")
    names += ("compressed", "compressed_peak", "compressed_lifetime")

    class VmInfo(ctypes.Structure):
        _fields_ = (
            ("virtual_size", ctypes.c_uint64),
            ("region_count", ctypes.c_int32),
            ("page_size", ctypes.c_int32),
            *((name, ctypes.c_uint64) for name in names),
        )

    system = ctypes.CDLL(None)
    info, count = VmInfo(), ctypes.c_uint32(ctypes.sizeof(VmInfo) // 4)
    task = ctypes.c_uint32.in_dll(system, "mach_task_self_")
    task_vm_info = 22
    if system.task_info(task, task_vm_info, ctypes.byref(info), ctypes.byref(count)) != 0:
        return MemoryKinds(None, None, None, None, None, "resident")
    return MemoryKinds(
        info.resident_size, info.internal, info.external, None, info.compressed, "resident"
    )


def memory_kinds(pid: int | None = None) -> MemoryKinds:
    """Return the memory of this process by kind, or on Linux of another one you may read.

    Raises ``OSError`` when the process does not exist and ``NotImplementedError`` for ``pid`` on
    other systems. Safe to call from any thread; nothing is kept between calls.
    """
    if sys.platform.startswith("linux"):
        return _linux(pid)
    if pid is not None:
        raise NotImplementedError("another process can only be read on Linux")
    if sys.platform == "win32":
        return _windows()
    if sys.platform == "darwin":
        return _macos()
    return MemoryKinds(None, None, None, None, None, "resident")
