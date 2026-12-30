"""Measure the peak memory of one job although the process has had higher peaks before.

A system keeps one high-water mark per process, and it never falls. After one large job every
later one seems to need as much. Linux can put the mark back to the present level, so here it is
put back before each job. Where that is not possible the mark still tells the truth about a job
that raised it, and for the others there is only an upper limit: their peak is ``None``.
"""

from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Protocol

#: After a reset the mark equals the resident memory, but for pages the system counts late.
_LATE = 16 << 20

_one_job = threading.Lock()


class JobPeakBusy(RuntimeError):
    """Another job is being measured: the process has one mark, so their peaks would mix."""


class MemorySource(Protocol):
    """Where the figures come from. Bytes, or ``None`` for what is not reported."""

    def reset(self) -> bool:
        """Lower the mark to the resident memory; ``False`` if that is not possible here."""
        ...

    def read(self) -> tuple[int | None, int | None]:
        """The resident memory now, and the high-water mark."""
        ...


def parse_resident(status: str) -> tuple[int | None, int | None]:
    """``VmRSS`` and ``VmHWM`` in bytes, from the text of ``/proc/<pid>/status``."""
    found: dict[str, int] = {}
    for line in status.splitlines():
        name, _, rest = line.partition(":")
        if name in ("VmRSS", "VmHWM"):
            number, *unit = rest.split() or [""]
            if number.isdigit() and unit == ["kB"]:
                found[name] = int(number) * 1024
    return found.get("VmRSS"), found.get("VmHWM")


class ProcSource:
    """This process, as Linux describes it. ``folder`` is for tests."""

    def __init__(self, folder: Path | str = "/proc/self") -> None:
        self._folder = Path(folder)

    def reset(self) -> bool:
        try:
            with open(self._folder / "clear_refs", "wb", buffering=0) as file:
                file.write(b"5")  # 5: only the mark; the other numbers clear page flags
        except OSError:
            return False
        return True

    def read(self) -> tuple[int | None, int | None]:
        try:
            return parse_resident((self._folder / "status").read_text())
        except OSError:
            return None, None


class _WindowsSource:
    def reset(self) -> bool:
        return False

    def read(self) -> tuple[int | None, int | None]:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = (
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("highest", ctypes.c_size_t),
                ("resident", ctypes.c_size_t),
                ("others", ctypes.c_size_t * 6),
            )

        kernel = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        ask = kernel.K32GetProcessMemoryInfo
        ask.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        counters = Counters(cb=ctypes.sizeof(Counters))
        if not ask(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None, None
        return counters.resident, counters.highest


class _PosixSource:
    def reset(self) -> bool:
        return False

    def read(self) -> tuple[int | None, int | None]:
        import resource

        highest = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # type: ignore[attr-defined]
        return None, highest if sys.platform == "darwin" else highest * 1024


def _this_system() -> MemorySource:
    if sys.platform.startswith("linux"):
        return ProcSource()
    return _WindowsSource() if sys.platform == "win32" else _PosixSource()


class JobPeak:
    """``with JobPeak() as job: work()``, then read ``job.peak``.

    ``peak``: the most resident memory of the process during the job, in bytes, or ``None`` when
    it cannot be known. ``at_most``: an upper limit, also known when ``peak`` is not. ``before``:
    the resident memory at the start. All are ``None`` until the job has ended, and are also set
    when it ends with an exception, which passes through.

    One job at a time: a second one raises :class:`JobPeakBusy`, whichever thread or task it is in.
    What other threads allocate meanwhile counts too. An object can be used again.
    """

    def __init__(self, source: MemorySource | None = None) -> None:
        self._source = source or _this_system()
        self._was_reset = False
        self._mark: int | None = None
        self.before: int | None = None
        self.peak: int | None = None
        self.at_most: int | None = None

    @property
    def growth(self) -> int | None:
        """What the job added at its highest point."""
        if self.peak is None or self.before is None:
            return None
        return max(0, self.peak - self.before)

    def __enter__(self) -> JobPeak:
        if not _one_job.acquire(blocking=False):
            raise JobPeakBusy("a job is already being measured in this process")
        try:
            self.peak = self.at_most = None
            asked = self._source.reset()
            self.before, self._mark = self._source.read()
            # Some sandboxes accept the request and ignore it, so look whether it had an effect.
            self._was_reset = (
                asked
                and self.before is not None
                and self._mark is not None
                and self._mark - self.before <= _LATE
            )
        except BaseException:
            _one_job.release()
            raise
        return self

    def __exit__(self, *error: object) -> None:
        try:
            _, highest = self._source.read()
            self.at_most = highest
            rose = highest is not None and self._mark is not None and highest > self._mark
            self.peak = highest if self._was_reset or rose else None
        finally:
            _one_job.release()
