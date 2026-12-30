"""Keep the interpreter's lock across calls that take only nanoseconds.

``ctypes.CDLL`` releases the global lock before every call and takes it again afterwards. For a
call of a few nanoseconds in a loop that costs more than the call, and far more while other
threads want the lock: the caller then waits up to a whole switching interval to get it back.
``ctypes.PyDLL`` keeps the lock. This is right only for functions that never block.
"""

from __future__ import annotations

import ctypes
import sys
from _ctypes import CFuncPtr
from collections.abc import Callable, Mapping, Sequence
from typing import Any

# Flags of a ctypes function type, as CPython defines them.
_CDECL, _USE_ERRNO, _USE_LASTERROR = 0x1, 0x8, 0x10


def keep_lock(
    library: ctypes.CDLL, signatures: Mapping[str, tuple[Sequence[Any], Any]]
) -> dict[str, Callable[..., Any]]:
    """Bind the named functions of a loaded library so that a call keeps the lock.

    ``signatures`` maps each name to ``(argtypes, restype)``. The answer maps each name to a new
    function object; the library and functions bound from it before are not changed. The
    library's ``use_errno`` and ``use_last_error`` settings are carried over. After each call
    ``ctypes`` also raises a Python exception that the function left pending.

    List only functions that return at once: nothing that reads or writes, sleeps, waits for a
    lock or another thread, works through input of unbounded size, or calls back into Python.
    While such a function runs no other Python thread does, and if it waits for one of them the
    program hangs. Callback arguments are refused; the rest cannot be checked. A library that is
    not safe for threads still needs its own lock. A free-threaded build has no lock to keep.

    Raises ``AttributeError`` for an unknown name, ``ValueError`` for a callback argument and for
    a ``stdcall`` library on 32 bit Windows.
    """
    flags = getattr(library, "_FuncPtr")._flags_  # noqa: B009
    if sys.platform == "win32" and sys.maxsize < 2**32 and not flags & _CDECL:
        raise ValueError("32 bit stdcall libraries cannot be bound with the lock kept")
    held = ctypes.PyDLL(
        library._name or "",  # not loaded again: the handle is given
        handle=library._handle,
        use_errno=bool(flags & _USE_ERRNO),
        use_last_error=bool(flags & _USE_LASTERROR),
    )
    bound: dict[str, Callable[..., Any]] = {}
    for name, (argtypes, restype) in signatures.items():
        if any(isinstance(kind, type) and issubclass(kind, CFuncPtr) for kind in argtypes):
            raise ValueError(f"{name} takes a callback: leave it on the usual binding")
        function = held[name]
        function.argtypes, function.restype = list(argtypes), restype
        bound[name] = function
    return bound
