"""Decide from the kernel's own counters whether a process was killed for lack of memory.

An exit code says that a process got SIGKILL, not from whom. A flag of the container says whether
its first process was killed, not whether a child was. Linux counts every such kill for the
control group (cgroup v2) of the victim, so the counter before and after a stretch of time is the
evidence. What cannot be read, or belongs to an instance that is gone, is unknown and not "no".
"""

from __future__ import annotations

import signal
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

#: Where cgroup v2 is mounted. Inside a container this is usually the container's own group.
MOUNT = Path("/sys/fs/cgroup")

_SIGKILL = int(getattr(signal, "SIGKILL", 9))


@dataclass(frozen=True)
class GroupCounters:
    """Kills since the group was made: ``total`` with the groups below it, ``own`` without.

    ``identity`` differs between two groups, also when one replaces the other in the same place.
    """

    identity: str | None
    total: int | None
    own: int | None


@dataclass(frozen=True)
class KillVerdict:
    """``killed``: was a process of the group killed for lack of memory? ``None``: unknown.

    ``kills`` counts them, ``below`` those in groups below this one. ``main_killed`` is about the
    process whose exit code was given: ``True`` if it ended by SIGKILL while a kill was counted.
    """

    killed: bool | None
    kills: int | None
    below: int | None
    main_killed: bool | None
    reason: str


def parse_events(text: str) -> int | None:
    """The ``oom_kill`` figure of a ``memory.events`` file, ``None`` if there is none."""
    for line in text.splitlines():
        name, _, value = line.partition(" ")
        if name == "oom_kill" and value.strip().isdigit():
            return int(value)
    return None


def cgroup_folder(proc_cgroup: str, mount: Path = MOUNT) -> Path | None:
    """The folder of the group named in the text of ``/proc/<pid>/cgroup``; ``None`` without v2."""
    for line in proc_cgroup.splitlines():
        if line.startswith("0::/"):
            return mount / line[len("0::/") :]
    return None


def _own_folder() -> Path:
    try:
        return cgroup_folder(Path("/proc/self/cgroup").read_text()) or MOUNT
    except OSError:
        return MOUNT


def _identity(folder: Path) -> str | None:
    try:
        facts = folder.stat()
    except OSError:
        return None
    return f"{facts.st_dev}:{facts.st_ino}"  # cgroup v2 gives every new group a new number


def read_counters(
    folder: Path, identity: Callable[[Path], str | None] = _identity
) -> GroupCounters:
    """Read both files. A figure that cannot be read is ``None``."""

    def count(name: str) -> int | None:
        try:
            return parse_events((folder / name).read_text())
        except (OSError, UnicodeDecodeError):
            return None

    before = identity(folder)
    total, own = count("memory.events"), count("memory.events.local")
    # A group replaced between the reads would mix two of them.
    return GroupCounters(before if before == identity(folder) else None, total, own)


def _was_sigkill(exit_code: int) -> bool:
    """-9 is how Python shows it, 137 how shells and containers do."""
    return exit_code in (-_SIGKILL, 128 + _SIGKILL)


class KillEvidence:
    """Take the counters now, and ask for a verdict later, as often as you like.

    ``folder`` is the group to watch; by default that of this process. ``identity`` tells one
    instance from the next; pass your own if a container's id and start time are at hand.
    Reading is all it does. Unreadable files never raise.
    """

    def __init__(
        self,
        folder: Path | str | None = None,
        *,
        identity: Callable[[Path], str | None] = _identity,
    ) -> None:
        self._folder = _own_folder() if folder is None else Path(folder)
        self._identity = identity
        self.before = read_counters(self._folder, identity)

    def verdict(self, exit_code: int | None = None) -> KillVerdict:
        """What happened since. ``exit_code`` is that of the main process, if it has ended."""
        before, after = self.before, read_counters(self._folder, self._identity)
        by_signal = None if exit_code is None else _was_sigkill(exit_code)
        if after.total is None or after.identity is None:
            return _unknown("the counters cannot be read now")
        if before.total is None or before.identity is None:
            return _unknown("the counters could not be read at the start")
        if after.identity != before.identity or after.total < before.total:
            # The counters of the first instance went away with it. Those of the new one start at 0.
            if after.total:
                return KillVerdict(
                    True, None, None, None, f"{after.total} in a new instance of the group"
                )
            return _unknown("the group is a new instance; the counters of the old one are gone")
        kills = after.total - before.total
        below = None
        if before.own is not None and after.own is not None:
            below = max(0, kills - (after.own - before.own))
        if not kills:
            reason = "no kill was counted"
            if by_signal:
                reason += "; the SIGKILL came from somebody else"
            return KillVerdict(False, 0, below, False, reason)
        if by_signal is None:
            victim = "whether the main process is among them is not known"
        else:
            victim = f"the main process {'ended by SIGKILL' if by_signal else 'is not among them'}"
        return KillVerdict(True, kills, below, by_signal, f"{kills} counted; {victim}")


def _unknown(reason: str) -> KillVerdict:
    return KillVerdict(None, None, None, None, reason)
