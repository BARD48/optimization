"""Find out who holds the memory that stays after a load.

Resident memory went from 200 to 900 MiB under load and stays there. That alone does not say that
the program leaks. The objects may be gone while the allocator keeps their room for the next load,
which is harmless. Or objects are still referenced, or sockets never closed. Here the process is
looked at three times, cold, loaded and idle again, and the owners are compared, not the total.
"""

from __future__ import annotations

import asyncio
import ctypes
import gc
import operator
import os
import sys
import threading
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, fields
from itertools import chain, compress, repeat, starmap
from typing import Any

SETTLED = "settled"
LIVE = "live objects grew"
HANDLES = "handles grew"
ALLOCATOR = "retained by the allocator"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class MemoryAnatomy:
    """What one process holds, by owner. ``None`` means that it cannot be read here.

    ``resident`` is the memory in use as the system sees it. ``live_python`` is the size of the
    Python objects that can be read without danger: a lower bound. ``blocks`` counts all pieces of
    memory that Python's allocator has given out. ``allocator_used`` and ``allocator_free`` are what
    the C allocator has given out and what it holds without need (glibc only). ``garbage`` counts
    objects in cycles that only the collector could end; it has just done so. ``tasks`` are the
    unfinished asyncio tasks of one loop, ``handles`` open files, sockets and, on Windows,
    everything else with a handle.
    """

    resident: int | None
    live_python: int
    blocks: int
    allocator_used: int | None
    allocator_free: int | None
    garbage: int
    tasks: int | None
    threads: int
    handles: int | None


@dataclass(frozen=True)
class RetainedVerdict:
    """``kind`` is one of the words of this module's constants, ``reason`` a sentence with figures.

    ``growth`` is idle minus cold for every part that could be read both times. ``given_back`` is
    the share of the rise under load that has gone again, ``None`` if there was none to speak of.
    """

    kind: str
    reason: str
    growth: dict[str, int] = field(default_factory=dict)
    given_back: float | None = None


def _or_none(read: Callable[[], int]) -> int | None:
    try:
        return read()
    except (OSError, AttributeError, ValueError):  # no such file or function on this system
        return None


def _resident() -> int:
    if sys.platform != "win32":
        with open("/proc/self/statm", "rb") as file:  # on Linux only
            return int(file.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    from ctypes import wintypes

    sizes = (
        "PeakWorkingSetSize WorkingSetSize PeakPagedPool PagedPool PeakNonPagedPool NonPagedPool "
        "PagefileUsage PeakPagefileUsage"
    )

    class Counters(ctypes.Structure):
        _fields_ = (
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            *((name, ctypes.c_size_t) for name in sizes.split()),
        )

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    ask = kernel.K32GetProcessMemoryInfo
    ask.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    counters = Counters(cb=ctypes.sizeof(Counters))
    if not ask(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(counters.WorkingSetSize)


def _handles() -> int:
    if sys.platform != "win32":
        return len(os.listdir("/proc/self/fd" if sys.platform == "linux" else "/dev/fd"))
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    count = wintypes.DWORD()
    if not kernel.GetProcessHandleCount(kernel.GetCurrentProcess(), ctypes.byref(count)):
        raise ctypes.WinError(ctypes.get_last_error())
    return int(count.value)


_MALLINFO = (
    "arena ordblks smblks hblks hblkhd usmblks fsmblks uordblks fordblks keepcost"  # its order
)


class _MallocInfo(ctypes.Structure):
    """``struct mallinfo2`` of glibc 2.33 and later."""

    _fields_ = tuple((name, ctypes.c_size_t) for name in _MALLINFO.split())


def _allocator() -> tuple[int, int] | tuple[None, None]:
    """Bytes the C allocator has given out, and bytes it holds free."""
    if sys.platform == "win32":
        return None, None
    try:
        ask = ctypes.CDLL(None).mallinfo2
    except AttributeError:  # any other C library
        return None, None
    ask.restype = _MallocInfo
    info = ask()
    return info.uordblks + info.hblkhd, info.fordblks


# The size of the live objects. The collector's list also holds objects that C code is still making,
# and other objects lead to things that have ended already. So nothing here follows references with
# gc.get_referents, and no code of the program runs: no __sizeof__, __class__, __eq__ or __hash__.

#: The types without references of their own, which the collector therefore does not know.
_PLAIN = frozenset(map(id, (str, bytes, bytearray, int, float, complex)))


def _place_reader(name: str) -> Callable[[Any, int], int | None]:
    read = ctypes.pythonapi[name]  # an object of our own, so its types are set for nobody else
    read.argtypes, read.restype = (ctypes.py_object, ctypes.c_ssize_t), ctypes.c_void_p
    return read


#: Address of what is in one place of a list or tuple, ``None`` if nothing is there yet.
_PLACE_IN: dict[type, Callable[[Any, int], int | None]] = {
    list: _place_reader("PyList_GetItem"),
    tuple: _place_reader("PyTuple_GetItem"),
}


def _parts(container: Any) -> list[Any]:
    """What is directly in a dict, list, tuple or set. Nothing if it is still being filled."""
    kind = type(container)
    if kind is dict:
        return [*container, *container.values()]
    if kind is list or kind is tuple:
        # tuple(generator) has empty places until it is done. To read one ends the process.
        try:
            if not all(map(_PLACE_IN[kind], repeat(container), range(len(container)))):
                return []
        except IndexError:  # another thread has just taken something out
            return []
    return list(container)


def _known() -> Iterator[Any]:
    """All objects that the collector knows. It asks for them only when it is used."""
    return chain.from_iterable(map(gc.get_objects, (None,)))


def _known_of(kind: type) -> Iterator[Any]:
    """Those that are exactly a ``kind``.

    The list of all objects is needed twice, and it contains the iterators made here. So nothing may
    be left that leads from them to it: such a cycle would keep every object in it until the next
    collection. (That is what ``itertools.tee`` does.) The list lies in ``box``, both readers come
    to its end, and the box is emptied, all of it before the caller gets control again.
    """
    box: list[list[Any]] = []
    fill = map(box.append, map(gc.get_objects, (None,)))
    objects = chain(chain.from_iterable(box), (None,))  # one more, so that the other one ends too
    chosen = compress(objects, map(operator.is_, map(type, chain.from_iterable(box)), repeat(kind)))
    empty = starmap(box.clear, ((),))
    return chain(filter(None, fill), chosen, filter(None, empty))


def _live_python() -> int:
    """Size of all objects the collector knows, and of the plain ones in their containers.

    A tuple that another thread is still filling may have no second owner, or that thread gets a
    ``SystemError``. Therefore ``sum`` and ``deque`` use up the iterators in one step of C code, in
    which no other thread runs, and only dicts, lists and sets are kept for longer.
    """
    total = sum(map(object.__sizeof__, _known()))
    dicts, lists, sets = deque(_known_of(dict)), deque(_known_of(list)), deque(_known_of(set))
    seen: set[int] = set()  # made after the others, so that it is not among them
    for container in chain(dicts, lists, sets):
        total += sys.getsizeof(container) - object.__sizeof__(container)  # its table
        waiting = [container]
        while waiting:
            for item in _parts(waiting.pop()):
                kind, known = type(item), gc.is_tracked(item)
                inner = kind is tuple or (kind is dict and not known)
                if (inner or id(kind) in _PLAIN) and id(item) not in seen:
                    seen.add(id(item))
                    if not known:
                        total += sys.getsizeof(item)
                    if inner:
                        waiting.append(item)
    return total


def memory_anatomy(loop: asyncio.AbstractEventLoop | None = None) -> MemoryAnatomy:
    """Collect garbage, then read who holds what in this process.

    It looks at every object, holds up other threads and the event loop for much of that time, and
    needs memory for its own lists: never call it in a timed run or on every request. ``tasks`` are
    counted for ``loop`` or for the running loop. Parts this system does not offer are ``None``.
    Other threads may go on working, except in a build of Python without the global lock.
    """
    garbage = gc.collect()
    blocks = sys.getallocatedblocks()
    used, free = _allocator()
    resident, handles = _or_none(_resident), _or_none(_handles)
    try:
        tasks: int | None = len(asyncio.all_tasks(loop))
    except RuntimeError:  # no loop is running
        tasks = None
    return MemoryAnatomy(
        resident=resident,
        live_python=_live_python(),
        blocks=blocks,
        allocator_used=used,
        allocator_free=free,
        garbage=garbage,
        tasks=tasks,
        threads=threading.active_count(),
        handles=handles,
    )


def _size(count: int) -> str:
    return f"{count / 2**20:.1f} MiB"


def _live_growth(growth: dict[str, int], tolerance: int, more: int) -> str | None:
    """What shows that more is in use than before, or ``None``."""
    for part in ("tasks", "threads"):
        if growth.get(part, 0) > more:
            return f"{growth[part]} more {part} are alive than before the load"
    if growth["live_python"] > tolerance:
        return f"Python objects hold {_size(growth['live_python'])} more than before"
    least = growth["blocks"] * 2 * ctypes.sizeof(ctypes.c_void_p)  # no block is smaller
    if least > tolerance:
        return f"Python has {growth['blocks']} more blocks in use, at least {_size(least)}"
    if growth.get("allocator_used", 0) > tolerance:
        return f"objects or C code use {_size(growth['allocator_used'])} more of the C allocator"
    return None


def explain_retained(
    cold: MemoryAnatomy,
    loaded: MemoryAnatomy,
    idle: MemoryAnatomy,
    *,
    tolerance: int = 8 * 2**20,
    more: int = 5,
) -> RetainedVerdict:
    """Say who holds what ``idle`` has more than ``cold``.

    Up to ``tolerance`` bytes and up to ``more`` handles, threads or tasks do not count. The first
    that applies: handles grew; live objects grew, tasks, threads and memory in use by C code
    included; resident memory settled; the allocator's free space explains at least half of the
    growth. Otherwise the owner is unknown, and so it is where a part that would be needed cannot be
    read.
    """
    if tolerance < 0 or more < 0:
        raise ValueError("tolerance and more must not be negative")
    growth = {
        part.name: getattr(idle, part.name) - getattr(cold, part.name)
        for part in fields(MemoryAnatomy)
        if getattr(idle, part.name) is not None and getattr(cold, part.name) is not None
    }

    def verdict(kind: str, reason: str) -> RetainedVerdict:
        return RetainedVerdict(kind, reason, growth, _given_back(cold, loaded, idle, tolerance))

    if growth.get("handles", 0) > more:
        return verdict(HANDLES, f"{growth['handles']} more handles are open than before the load")
    if (reason := _live_growth(growth, tolerance, more)) is not None:
        return verdict(LIVE, reason)
    if "resident" not in growth:
        return verdict(UNKNOWN, "no owner grew, but resident memory cannot be read here")
    kept, blocks = growth["resident"], growth["blocks"]
    if kept <= tolerance:
        return verdict(SETTLED, f"resident memory is {_size(kept)} above the start")
    if "allocator_free" not in growth:
        return verdict(
            UNKNOWN,
            f"{_size(kept)} stayed with {blocks} more blocks in use; the allocator's free space "
            "cannot be read here",
        )
    free = growth["allocator_free"]
    if 2 * free >= kept:
        return verdict(
            ALLOCATOR, f"{_size(kept)} stayed, and the allocator has {_size(free)} more free space"
        )
    return verdict(
        UNKNOWN,
        f"{_size(kept)} stayed with {blocks} more blocks in use, and neither objects nor free "
        "space explain it",
    )


def _given_back(cold: Any, loaded: Any, idle: Any, tolerance: int) -> float | None:
    if None in (cold.resident, loaded.resident, idle.resident):
        return None
    rise = loaded.resident - cold.resident
    return (loaded.resident - idle.resident) / rise if rise > tolerance else None
