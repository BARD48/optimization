"""A diagnostic wrapper around a pool: who took each resource, and what happened to it.

A pool knows that a connection is busy. It does not know that the task that took it has ended, nor
which path led there. For a diagnostic run, acquire and release are wrapped: each resource is
tagged with the task or thread that last took it and keeps a short history. A check finds
resources that are busy although their owner has ended, and groups them by what they have in
common, so that a thousand leaks show up as a few causes.

Only weak references to resources, tasks and threads are kept. Nothing lives longer because of
the watch.
"""

from __future__ import annotations

import asyncio
import inspect
import os
import sys
import threading
import time
import weakref
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial, wraps
from typing import Any

Stack = tuple[str, ...]
#: State, lease, where it was taken and where its owner was cancelled.
_Cause = tuple[str, tuple[str, ...], Stack, tuple[Stack, ...]]

_MOST_CANCELS = 4
_EXAMPLES = 3


def _stack(depth: int) -> Stack:
    """The callers, innermost first, without the frames of this module. No frame is kept."""
    frame: Any = sys._getframe(1)
    found: list[str] = []
    while frame is not None and len(found) < depth:
        code = frame.f_code
        if code.co_filename != __file__:
            found.append(
                f"{code.co_qualname} ({os.path.basename(code.co_filename)}:{frame.f_lineno})"
            )
        frame = frame.f_back
    return tuple(found)


class _NotedTask(asyncio.Task[Any]):
    """A task that remembers from where it was asked to stop."""

    def __init__(self, coro: Any, *, depth: int, **options: Any) -> None:
        self.cancel_stacks: list[Stack] = []
        self._depth = depth
        super().__init__(coro, **options)

    def cancel(self, msg: Any = None) -> bool:
        if not self.done() and len(self.cancel_stacks) < _MOST_CANCELS:
            self.cancel_stacks.append(_stack(self._depth))
        return super().cancel(msg)


@dataclass(frozen=True)
class AbandonedCause:
    """Resources that were abandoned in the same way.

    ``state``: how the owner left. ``lease``: what happened to the resource since it was last
    taken. ``taken_at`` and ``cancelled_at``: the stacks, innermost frame first. ``owners`` names
    a few of the owners, and ``history`` is the longer history of the first resource found.
    """

    state: str
    lease: tuple[str, ...]
    taken_at: Stack
    cancelled_at: tuple[Stack, ...]
    count: int
    owners: tuple[str, ...]
    history: tuple[str, ...]


class _Record:
    def __init__(self, history: int) -> None:
        self.resource: weakref.ref[Any]
        self.owner: weakref.ref[Any] | None = None
        self.owner_name = ""
        self.cancels: list[Stack] = []
        self.taken_at: Stack = ()
        self.history: deque[str] = deque(maxlen=history)
        self.lease: deque[str] = deque(maxlen=history)
        self.busy = self.declared = self.reported = False
        self.ended_since: float | None = None
        self.generation = 0

    def note(self, event: str) -> None:
        self.history.append(event)
        self.lease.append(event)


def _current_owner() -> asyncio.Task[Any] | threading.Thread:
    try:
        task = asyncio.current_task()
    except RuntimeError:  # no event loop in this thread
        task = None
    return task if task is not None else threading.current_thread()


def _has_ended(owner: object) -> bool:
    if owner is None:
        return True
    if isinstance(owner, threading.Thread):
        return not owner.is_alive()
    done = getattr(owner, "done", None)
    return bool(done()) if done is not None else False


def _first_argument(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    return args[0] if args else next(iter(kwargs.values()), None)


class LeaseWatch:
    """Watches the resources of pools. For a diagnostic run; :meth:`remove` takes it out again.

    A finding is a resource that is busy although its owner has ended at least ``grace`` seconds
    before, counted from the first check that saw it. Each is reported once for each lease. At
    most ``max_resources`` living resources are followed (later ones count in ``unwatched``) and
    ``max_causes`` different causes kept (later ones count in ``uncounted``). Safe for threads.
    """

    def __init__(
        self,
        *,
        grace: float = 5.0,
        history: int = 8,
        depth: int = 5,
        max_resources: int = 10_000,
        max_causes: int = 100,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if grace < 0 or min(history, depth, max_resources, max_causes) < 1:
            raise ValueError("grace from 0, history, depth and both limits from 1")
        self._grace, self._history, self._depth = grace, history, depth
        self._max_resources, self._max_causes = max_resources, max_causes
        self._clock = clock
        # Re-entrant: the collector may end a resource, and so call _gone, inside any method.
        self._lock = threading.RLock()
        self._records: dict[int, _Record] = {}
        self._causes: dict[_Cause, tuple[int, list[str], tuple[str, ...]]] = {}
        self._undo: list[Callable[[], None]] = []
        self._removed = False
        self.unwatched = 0
        self.uncounted = 0

    def instrument(
        self, pool: object, *, acquire: str = "acquire", release: str = "release"
    ) -> None:
        """Wrap ``pool.acquire`` and ``pool.release``, plain or ``async``, on this one object.

        ``acquire`` must return the resource, an object that can be referenced weakly.
        ``release`` gets it as its first argument. Calls and results are passed on unchanged.
        """
        self._patch(pool, acquire, self._wrap_acquire(getattr(pool, acquire)))
        self._patch(pool, release, self._wrap_release(getattr(pool, release)))

    def note_cancels(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        """Make new tasks of ``loop`` remember who cancels them, through a task factory.

        Tasks that exist already are not noted. ``RuntimeError`` if the loop has a factory.
        """
        loop = loop or asyncio.get_running_loop()
        if loop.get_task_factory() is not None:
            raise RuntimeError("the loop already has a task factory, which would be replaced")
        depth = self._depth

        def factory(loop: asyncio.AbstractEventLoop, coro: Any, **options: Any) -> _NotedTask:
            return _NotedTask(coro, loop=loop, depth=depth, **options)

        loop.set_task_factory(factory)  # type: ignore[arg-type]

        def undo() -> None:
            if loop.get_task_factory() is factory:
                loop.set_task_factory(None)

        self._undo.append(undo)

    def taken(self, resource: object) -> None:
        """Say that the current task or thread has taken ``resource``. For pools that
        :meth:`instrument` does not fit, for example with a context manager.
        """
        if self._removed:
            return
        owner = _current_owner()
        stack = _stack(self._depth)
        with self._lock:
            record = self._record(resource)
            if record is None:
                return
            record.generation += 1
            record.owner = weakref.ref(owner)
            record.owner_name = (
                owner.name if isinstance(owner, threading.Thread) else owner.get_name()
            )
            record.cancels = getattr(owner, "cancel_stacks", [])
            record.taken_at = stack
            record.busy, record.declared, record.reported = True, False, False
            record.ended_since = None
            record.lease.clear()
            record.note("taken")

    def released(self, resource: object) -> None:
        """Say that ``resource`` has been given back."""
        with self._lock:
            record = self._find(resource)
            if record is not None:
                record.busy = False
                record.note("released")

    def handed_over(self, resource: object, to: object = None) -> None:
        """Ownership passes on purpose: to the task or thread ``to``, or, without it, to nobody
        in particular, and the resource is not reported until it is taken again.
        """
        with self._lock:
            record = self._find(resource)
            if record is None:
                return
            record.note("handed over")
            record.ended_since, record.reported = None, False
            if to is None:
                record.declared = True
                return
            record.declared = False
            record.owner = weakref.ref(to)
            record.owner_name = str(getattr(to, "name", "") or getattr(to, "get_name", str)())
            record.cancels = getattr(to, "cancel_stacks", [])

    def check(self) -> int:
        """Look for abandoned resources now. Returns how many were found by this call."""
        now = self._clock()
        found = 0
        with self._lock:
            for record in list(self._records.values()):
                if not record.busy or record.declared or record.reported:
                    continue
                owner = None if record.owner is None else record.owner()
                if not _has_ended(owner):
                    record.ended_since = None
                    continue
                if record.ended_since is None:
                    record.ended_since = now
                if now - record.ended_since >= self._grace:
                    record.reported = True
                    state = "cancel requested" if record.cancels else "ended without a cancel"
                    self._count(record, state)
                    found += 1
        return found

    async def watch(self, interval: float = 1.0) -> None:
        """Call :meth:`check` every ``interval`` seconds until cancelled."""
        if interval <= 0:
            raise ValueError("interval must be above 0")
        while True:
            await asyncio.sleep(interval)
            self.check()

    def causes(self) -> tuple[AbandonedCause, ...]:
        """What was found so far, the most frequent cause first."""
        with self._lock:
            made = [
                AbandonedCause(*key, count, tuple(owners), history)
                for key, (count, owners, history) in self._causes.items()
            ]
        return tuple(sorted(made, key=lambda cause: -cause.count))

    @property
    def followed(self) -> int:
        """Living resources that are being followed."""
        return len(self._records)

    def remove(self) -> None:
        """Undo the wrapping and the task factory and forget the resources. Causes stay."""
        self._removed = True
        while self._undo:
            self._undo.pop()()
        with self._lock:
            self._records.clear()

    def __enter__(self) -> LeaseWatch:
        return self

    def __exit__(self, *error: object) -> None:
        self.remove()

    def _patch(self, owner: object, name: str, replacement: Callable[..., Any]) -> None:
        own = vars(owner).get(name, self)
        setattr(owner, name, replacement)
        if own is self:
            self._undo.append(lambda: delattr(owner, name))
        else:
            self._undo.append(lambda: setattr(owner, name, own))

    def _wrap_acquire(self, original: Callable[..., Any]) -> Callable[..., Any]:
        if inspect.iscoroutinefunction(original):

            @wraps(original)
            async def acquire_async(*args: Any, **kwargs: Any) -> Any:
                resource = await original(*args, **kwargs)
                self.taken(resource)
                return resource

            return acquire_async

        @wraps(original)
        def acquire(*args: Any, **kwargs: Any) -> Any:
            resource = original(*args, **kwargs)
            if inspect.isawaitable(resource):
                self.unwatched += 1
            else:
                self.taken(resource)
            return resource

        return acquire

    def _wrap_release(self, original: Callable[..., Any]) -> Callable[..., Any]:
        if inspect.iscoroutinefunction(original):

            @wraps(original)
            async def release_async(*args: Any, **kwargs: Any) -> Any:
                resource = _first_argument(args, kwargs)
                lease = self._generation(resource)
                try:
                    result = await original(*args, **kwargs)
                except BaseException as error:
                    self._release_failed(resource, lease, error)
                    raise
                self._release_done(resource, lease)
                return result

            return release_async

        @wraps(original)
        def release(*args: Any, **kwargs: Any) -> Any:
            resource = _first_argument(args, kwargs)
            lease = self._generation(resource)
            try:
                result = original(*args, **kwargs)
            except BaseException as error:
                self._release_failed(resource, lease, error)
                raise
            self._release_done(resource, lease)
            return result

        return release

    def _generation(self, resource: object) -> int | None:
        with self._lock:
            record = self._find(resource)
            return None if record is None else record.generation

    def _release_done(self, resource: object, lease: int | None) -> None:
        with self._lock:
            record = self._find(resource)
            # Another task may have taken it while the release was still going on.
            if record is not None and record.generation == lease:
                self.released(resource)

    def _release_failed(self, resource: object, lease: int | None, error: BaseException) -> None:
        with self._lock:
            record = self._find(resource)
            if record is not None and record.generation == lease:
                if isinstance(error, asyncio.CancelledError):
                    record.note("release cancelled")
                else:
                    record.note(f"release raised {type(error).__name__}")

    def _find(self, resource: object) -> _Record | None:
        record = self._records.get(id(resource))
        return record if record is not None and record.resource() is resource else None

    def _record(self, resource: object) -> _Record | None:
        record = self._find(resource)
        if record is not None:
            return record
        if len(self._records) >= self._max_resources:
            self.unwatched += 1
            return None
        record = _Record(self._history)
        try:
            record.resource = weakref.ref(resource, partial(self._gone, id(resource)))
        except TypeError:
            self.unwatched += 1
            return None
        self._records[id(resource)] = record
        return record

    def _gone(self, key: int, reference: weakref.ref[Any]) -> None:
        with self._lock:
            record = self._records.get(key)
            if record is None or record.resource is not reference:
                return
            del self._records[key]
            if record.busy and not record.declared and not record.reported:
                self._count(record, "resource dropped while busy")

    def _count(self, record: _Record, state: str) -> None:
        key = (state, tuple(record.lease), record.taken_at, tuple(record.cancels))
        known = self._causes.get(key)
        if known is None:
            if len(self._causes) >= self._max_causes:
                self.uncounted += 1
                return
            self._causes[key] = (1, [record.owner_name], tuple(record.history))
            return
        count, owners, history = known
        if len(owners) < _EXAMPLES:
            owners.append(record.owner_name)
        self._causes[key] = (count + 1, owners, history)
