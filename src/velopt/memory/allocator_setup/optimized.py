"""Keep glibc's allocator from holding on to large buffers that were freed long ago.

glibc takes a large buffer from the system as a mapping of its own and gives it back at once when
it is freed. But it adapts: after a mapped buffer was freed, it raises the size from which it does
so, up to 32 MiB, and serves the next ones from the heap. There a freed buffer stays part of the
process as long as anything behind it is alive. A fixed threshold switches the adapting off.

The allocator reads these settings once, when a program starts. So they belong into the
environment of the child process, before it starts; a running process cannot change them this way.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

#: glibc ignores a threshold beyond this.
LARGEST = 32 * 1024 * 1024 if sys.maxsize > 2**32 else 512 * 1024

_MAP = ("MALLOC_MMAP_THRESHOLD_", "glibc.malloc.mmap_threshold")
_TRIM = ("MALLOC_TRIM_THRESHOLD_", "glibc.malloc.trim_threshold")


class UnsupportedAllocator(RuntimeError):
    """The settings would have no effect here: another system, C library or allocator."""


def _obstacle(environment: Mapping[str, str]) -> str | None:
    if not sys.platform.startswith("linux"):
        return f"these settings belong to glibc on Linux, this is {sys.platform}"
    try:
        library = os.confstr("CS_GNU_LIBC_VERSION") or ""
    except (AttributeError, OSError, ValueError):
        library = ""
    if not library.startswith("glibc"):
        return "these settings belong to glibc, this system has another C library"
    if "malloc" in environment.get("LD_PRELOAD", ""):
        return "LD_PRELOAD names another allocator, which does not read these settings"
    return None


def supported(environment: Mapping[str, str] | None = None) -> bool:
    """Whether a child with ``environment`` (default: that of this process) heeds the settings.

    Judged by the C library of *this* Python, so it holds for children on the same system.
    """
    return _obstacle(os.environ if environment is None else environment) is None


def allocator_environment(
    threshold: int = 128 * 1024,
    *,
    trim: int | None = None,
    environment: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return a copy of ``environment`` (default: that of this process) with fixed thresholds.

    Buffers of ``threshold`` bytes and more are mapped apart and returned when they are freed.
    ``trim`` is how much free space may stay at the end of the heap; by default ``threshold``.
    A setting that is there already, as a variable or in ``GLIBC_TUNABLES``, is left as it is.

    Pass the result as ``env=`` to ``subprocess``. Neither this process nor ``os.environ`` is
    changed. Raises :class:`UnsupportedAllocator` where the settings would do nothing.
    """
    trim = threshold if trim is None else trim
    if not 4096 <= threshold <= LARGEST:
        raise ValueError(f"threshold must be between 4096 and {LARGEST} bytes")
    if trim < 0:
        raise ValueError("trim must not be negative")
    result = dict(os.environ if environment is None else environment)
    obstacle = _obstacle(result)
    if obstacle:
        raise UnsupportedAllocator(obstacle)
    chosen = {part.partition("=")[0] for part in result.get("GLIBC_TUNABLES", "").split(":")}
    for (variable, tunable), value in ((_MAP, threshold), (_TRIM, trim)):
        if tunable not in chosen:
            result.setdefault(variable, str(value))
    return result
