"""From the paths that changed to the jobs that can be affected, through a map of who uses what."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Selection:
    """The jobs to run, in the order of the map. ``full`` means all of them, for this ``reason``."""

    jobs: tuple[str, ...]
    full: bool
    reason: str


@dataclass(frozen=True)
class DependencyMap:
    """``uses`` maps **every** known path to the paths it uses; ``jobs`` maps a job to its paths.

    A path that uses nothing stands in ``uses`` with an empty collection. Only what is listed is
    known: a file that a program opens by a computed name must be added by whoever makes the map.
    """

    uses: Mapping[str, Collection[str]]
    jobs: Mapping[str, Collection[str]]

    def problems(self) -> list[str]:
        """What makes the map unusable; an empty list if it can be trusted to be complete."""
        found: list[str] = []
        known = self.uses if isinstance(self.uses, Mapping) else {}
        for name, part in (("uses", self.uses), ("jobs", self.jobs)):
            if not isinstance(part, Mapping) or not part:
                found.append(f"{name} is not a mapping with entries")
                continue
            for owner, paths in part.items():
                if isinstance(paths, str | bytes) or not isinstance(paths, Collection):
                    found.append(f"{name}: {owner!r} does not have a list of paths")
                    continue
                found += [
                    f"{name}: {owner!r} names {path!r}, which is not in the map"
                    for path in paths
                    if path not in known
                ]
                if name == "jobs" and not paths:
                    found.append(f"jobs: {owner!r} has no path, so nothing would ever start it")
        return found


def _plain(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./")


def affected_jobs(
    changed: Iterable[str] | None,
    dependencies: DependencyMap,
    *,
    runs_since_full: int = 0,
    full_every: int | None = None,
    seconds_since_full: float | None = None,
    full_after: float | None = None,
) -> Selection:
    """The jobs that use a changed path, directly or through others, however long the way.

    ``changed`` holds the added, changed and deleted paths, for a renamed file both names, written
    as in the map (``\\`` and a leading ``./`` are understood). All jobs are selected if

    * ``changed`` is ``None``, which means that nobody knows what changed;
    * the map has :meth:`~DependencyMap.problems`;
    * a changed path is not in the map, for example a new file or a setting nobody thought of;
    * ``full_every`` is given and this would be that run since the last full one;
    * ``full_after`` is given and the last full run is that many seconds ago, or unknown.

    Circles in the map are fine. The function changes nothing and keeps no state.
    """
    if full_every is not None and full_every < 1:
        raise ValueError("full_every must be at least 1")
    if full_after is not None and not full_after >= 0:
        raise ValueError("full_after must not be negative")

    def everything(reason: str) -> Selection:
        jobs = dependencies.jobs if isinstance(dependencies.jobs, Mapping) else {}
        return Selection(tuple(jobs), True, reason)

    problems = dependencies.problems()
    if problems:
        return everything(f"the map cannot be used: {problems[0]}")
    if changed is None:
        return everything("it is not known what changed")
    if full_every is not None and runs_since_full + 1 >= full_every:
        return everything(f"every run number {full_every} is a full one")
    if full_after is not None and (seconds_since_full is None or seconds_since_full >= full_after):
        return everything("the last full run is too long ago or unknown")
    reached = {_plain(path) for path in changed}
    unknown = sorted(reached - dependencies.uses.keys())
    if unknown:
        return everything(f"{unknown[0]!r} is not in the map")

    users: dict[str, list[str]] = {}
    for user, used in dependencies.uses.items():
        for path in used:
            users.setdefault(path, []).append(user)
    waiting = list(reached)
    while waiting:
        for user in users.get(waiting.pop(), ()):
            if user not in reached:
                reached.add(user)
                waiting.append(user)
    chosen = tuple(job for job, paths in dependencies.jobs.items() if not reached.isdisjoint(paths))
    return Selection(chosen, False, f"{len(chosen)} of {len(dependencies.jobs)} jobs are affected")
