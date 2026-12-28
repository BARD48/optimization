"""Split the memory of a group of processes into what the kernel can drop and what it cannot.

A container shows one figure, and it is close to the limit most of the time, because the kernel
fills free memory with file pages. That is no danger: they are dropped when somebody needs the
room. Memory of the programs themselves, shared segments and kernel structures cannot be dropped.
Linux (cgroup v2) lists all parts in ``memory.stat``; the trap is that shared memory is counted
there as part of the files.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_KERNEL_PARTS = ("kernel_stack", "pagetables", "percpu", "vmalloc", "slab")


@dataclass(frozen=True)
class GroupMemory:
    """Bytes. ``None`` means that this kernel does not report the figure, or nobody gave it.

    ``total`` is what the limit is compared with. ``anonymous`` is the programs' own memory,
    ``shared`` shared segments and files in memory, ``kernel`` the kernel's work for the group,
    ``sockets`` network buffers, ``files`` cached pages of files on disk, without the shared ones.
    ``unwritten`` is the part of ``files`` that must be written to disk before it can go, and
    ``kernel_caches`` the part of ``kernel`` that can be dropped. ``raw`` holds every line of
    ``memory.stat``, also those that are not used here.
    """

    total: int | None
    anonymous: int | None
    shared: int | None
    kernel: int | None
    sockets: int | None
    files: int | None
    unwritten: int | None
    kernel_caches: int | None
    raw: Mapping[str, int]

    @property
    def droppable(self) -> int | None:
        """What the kernel can take back at once: clean file pages and its own caches."""
        if self.files is None or self.unwritten is None:
            return None
        return max(0, self.files - self.unwritten) + (self.kernel_caches or 0)

    @property
    def needed(self) -> int | None:
        """What would remain if everything droppable went. Compare *this* with the limit."""
        droppable = self.droppable
        if self.total is None or droppable is None:
            return None
        return max(0, self.total - droppable)

    @property
    def unexplained(self) -> int | None:
        """The total minus all parts. Small differences are normal: counters lag a little."""
        parts = (self.total, self.anonymous, self.shared, self.kernel, self.sockets, self.files)
        if any(part is None for part in parts):
            return None
        total, *rest = (part or 0 for part in parts)
        return total - sum(rest)


def _parse(stat: str) -> dict[str, int]:
    found = {}
    for line in stat.splitlines():
        name, _, value = line.partition(" ")
        if value.strip().isdigit():
            found[name] = int(value)
    return found


def split_group_memory(stat: str, current: str | None = None) -> GroupMemory:
    """Build the split from the texts of ``memory.stat`` and ``memory.current`` (cgroup v2).

    Lines that are not a name and a number are skipped.
    """
    raw = _parse(stat)
    shared, files = raw.get("shmem"), raw.get("file")
    kernel = raw.get("kernel")
    if kernel is None and all(name in raw for name in ("kernel_stack", "slab")):
        kernel = sum(raw.get(name, 0) for name in _KERNEL_PARTS)  # before Linux 5.18
    unwritten = None
    if "file_dirty" in raw and "file_writeback" in raw:
        unwritten = raw["file_dirty"] + raw["file_writeback"]
    text = (current or "").strip()
    return GroupMemory(
        total=int(text) if text.isdigit() else None,
        anonymous=raw.get("anon"),
        shared=shared,
        kernel=kernel,
        sockets=raw.get("sock"),
        files=None if files is None or shared is None else max(0, files - shared),
        unwritten=unwritten,
        kernel_caches=raw.get("slab_reclaimable"),
        raw=raw,
    )


def read_group_memory(folder: str | Path = "/sys/fs/cgroup") -> GroupMemory:
    """Read the group whose folder is given; the default is the own group inside a container.

    Raises ``FileNotFoundError`` where there is no cgroup v2. The root group of a machine has no
    ``memory.current``, so its ``total`` is ``None``.
    """
    group = Path(folder)
    try:
        current: str | None = (group / "memory.current").read_text()
    except FileNotFoundError:
        current = None
    return split_group_memory((group / "memory.stat").read_text(), current)
