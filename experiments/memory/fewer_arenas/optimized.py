"""Let the threads of a child process share a few of glibc's arenas instead of having one each.

glibc gives new threads heaps of their own, called arenas, up to eight for each processor core, so
that they need not wait for each other. What one thread frees stays in its arena and is of no use
to the others. With fewer arenas the free space is shared, and the threads share a lock too.

The setting is read when a program starts, so it belongs into the environment of the child.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

VARIABLE = "MALLOC_ARENA_MAX"
_TUNABLE = "glibc.malloc.arena_max"


class UnsupportedAllocator(RuntimeError):
    """The setting would have no effect here: another system, C library or allocator."""


def _obstacle(environment: Mapping[str, str]) -> str | None:
    if not sys.platform.startswith("linux"):
        return f"arenas are a matter of glibc on Linux, this is {sys.platform}"
    try:
        library = os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (AttributeError, OSError, ValueError):
        library = ""
    if not library.startswith("glibc"):
        return "arenas are a matter of glibc, this system has another C library"
    if "malloc" in environment.get("LD_PRELOAD", ""):
        return "LD_PRELOAD names another allocator, which does not read this setting"
    return None


def supported(environment: Mapping[str, str] | None = None) -> bool:
    """Whether a child with ``environment`` (default: that of this process) heeds the setting."""
    return _obstacle(os.environ if environment is None else environment) is None


def arena_environment(
    arenas: int = 2, *, environment: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Return a copy of ``environment`` (default: that of this process) with a limit of arenas.

    A limit that is there already, as a variable or in ``GLIBC_TUNABLES``, is left as it is. Pass
    the result as ``env=`` to ``subprocess``; this process is not changed. Raises
    :class:`UnsupportedAllocator` where the setting would do nothing.
    """
    if arenas < 1:
        raise ValueError("arenas must be at least 1")
    result = dict(os.environ if environment is None else environment)
    obstacle = _obstacle(result)
    if obstacle:
        raise UnsupportedAllocator(obstacle)
    chosen = {part.partition("=")[0] for part in result.get("GLIBC_TUNABLES", "").split(":")}
    if _TUNABLE not in chosen:
        result.setdefault(VARIABLE, str(arenas))
    return result
