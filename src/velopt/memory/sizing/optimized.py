"""How much memory a service, a heap, a cache or an index needs, from what is known.

Every function is pure and takes sizes in **whole bytes**. What is needed is rounded up, what may
be used is rounded down. Write sizes as ``512 * MIB``. A size that is not a whole number is
refused: ``0.5`` was meant as gigabytes.
"""

from __future__ import annotations

from math import ceil, isfinite
from typing import NamedTuple

KIB = 1 << 10
MIB = 1 << 20
GIB = 1 << 30


def _whole(name: str, value: int, least: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name} must be a whole number, not {value!r}")
    if value < least:
        raise ValueError(f"{name} must be at least {least}, not {value}")


def container_budget(
    fixed_bytes: int, worker_bytes: int, peak_workers: int, *, headroom: float = 0.2
) -> int:
    """The hard memory limit for a process group.

    ``(fixed + worker * peak workers) * (1 + headroom)``. ``fixed_bytes`` is what is there without
    any work: interpreter, libraries, loaded models, caches at their bound. ``worker_bytes`` is
    what one piece of work adds at **its** peak. ``peak_workers`` is how many run at the same time
    at most, so something must enforce that number. ``headroom`` is for what was not measured:
    fragmentation, growth, an unusual input.
    """
    _whole("fixed_bytes", fixed_bytes, 0)
    _whole("worker_bytes", worker_bytes, 0)
    _whole("peak_workers", peak_workers, 0)
    if not (isfinite(headroom) and headroom >= 0):
        raise ValueError(f"headroom is a share such as 0.2, not {headroom!r}")
    need = fixed_bytes + worker_bytes * peak_workers
    return need + ceil(need * headroom)


def heap_target(live_peak_bytes: int, hard_limit_bytes: int, *, headroom: float = 0.1) -> int:
    """The soft limit for a managed heap, at which its collector starts to work harder.

    ``hard limit * (1 - headroom)``, if that lies above ``live_peak_bytes``, the most that is
    reachable at one moment. ``headroom`` is the share of the hard limit left for everything outside
    the heap, such as stacks, native buffers and code; it must be above 0 and below 1.

    Raises ``ValueError`` when the result would not be above the live set. A collector with such a
    limit can never reach it and runs without pause: raise the hard limit or keep less alive. The
    room between the live set and the result decides how often it has to run.
    """
    _whole("live_peak_bytes", live_peak_bytes, 0)
    _whole("hard_limit_bytes", hard_limit_bytes, 1)
    if not 0 < headroom < 1:
        raise ValueError(f"headroom is a share between 0 and 1, not {headroom!r}")
    target = hard_limit_bytes - ceil(hard_limit_bytes * headroom)
    if target <= live_peak_bytes:
        raise ValueError(
            f"no soft limit fits: {target} bytes are left below the hard limit of "
            f"{hard_limit_bytes}, and {live_peak_bytes} are alive at the peak"
        )
    return target


class CacheSplit(NamedTuple):
    """How the memory that private use leaves over is divided."""

    buffer_bytes: int
    page_cache_bytes: int


def split_cache(limit_bytes: int, private_bytes: int, hot_bytes: int) -> CacheSplit:
    """Divide one memory limit between a store's own buffer and the system's page cache.

    ``private_bytes`` is what connections, sorting and the program itself take at their peak. Of the
    rest, the buffer gets ``hot_bytes``, the size of the structures that are read all the time, or
    everything if they do not fit. What then remains is left to the page cache. The three parts
    add up to the limit. Pages in the buffer were often read through the page cache, so a buffer far
    beyond the hot part holds data twice.

    Raises ``ValueError`` when ``private_bytes`` alone is above the limit.
    """
    _whole("limit_bytes", limit_bytes, 0)
    _whole("private_bytes", private_bytes, 0)
    _whole("hot_bytes", hot_bytes, 0)
    left = limit_bytes - private_bytes
    if left < 0:
        raise ValueError(
            f"private memory of {private_bytes} bytes alone exceeds the limit of {limit_bytes}"
        )
    buffer = min(hot_bytes, left)
    return CacheSplit(buffer, left - buffer)


def pages_for_shared_buffer(buffer_bytes: int, page_bytes: int = 4 * KIB) -> int:
    """How many memory pages a buffer covers: also the number of large pages to reserve for it."""
    _whole("buffer_bytes", buffer_bytes, 0)
    _whole("page_bytes", page_bytes, 512)
    if page_bytes & (page_bytes - 1):
        raise ValueError(f"page_bytes must be a power of two, not {page_bytes}")
    return -(-buffer_bytes // page_bytes)


def page_table_bytes(
    buffer_bytes: int, connections: int, *, page_bytes: int = 4 * KIB, entry_bytes: int = 8
) -> int:
    """Page tables for a shared buffer that ``connections`` processes have mapped.

    ``pages * entry * connections``. The buffer exists once, but every process has its own table
    entry for each page that it touched. This is the cost when all have touched everything, for the
    lowest level of the table; the levels above add a few thousandths. Threads share one table, so
    a server with threads counts as one connection.
    """
    _whole("connections", connections, 0)
    _whole("entry_bytes", entry_bytes, 1)
    return pages_for_shared_buffer(buffer_bytes, page_bytes) * entry_bytes * connections


def graph_index_bytes(
    rows: int,
    dimensions: int,
    links: int,
    *,
    component_bytes: int = 4,
    link_bytes: int = 8,
    row_overhead_bytes: int = 64,
) -> int:
    """Memory to build a layered neighbour graph (HNSW) over ``rows`` vectors.

    ``rows * (dimensions * component + (2 * links + links / (links - 1)) * link + overhead)``.
    A row has room for ``2 * links`` neighbours in the lowest layer and ``links`` in each higher
    one; it reaches ``1 / (links - 1)`` higher layers on average. ``links`` is the parameter often
    called ``M``. ``component_bytes`` is 4 for 32 bit floats and 2 for 16 bit ones. The last two
    defaults are typical, not exact: take them from the implementation you use.
    """
    _whole("rows", rows, 0)
    _whole("dimensions", dimensions, 1)
    _whole("links", links, 2)
    _whole("component_bytes", component_bytes, 1)
    _whole("link_bytes", link_bytes, 1)
    _whole("row_overhead_bytes", row_overhead_bytes, 0)
    vectors = rows * dimensions * component_bytes
    lowest = rows * 2 * links * link_bytes
    higher = -(-rows * links * link_bytes // (links - 1))
    return vectors + lowest + higher + rows * row_overhead_bytes
