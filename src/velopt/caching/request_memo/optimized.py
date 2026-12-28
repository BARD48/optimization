"""A memory that lives exactly as long as one request.

Several parts of a request ask for the same thing: the user, the permissions, a setting. A shared
cache would need an expiry and an invalidation. A memory that begins and ends with the request
needs neither, and no other request can see into it.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import threading
from collections.abc import Callable, Hashable, Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TypeVar, cast

F = TypeVar("F", bound=Callable[..., Any])


class _Shared:
    """A coroutine's work, and how many callers wait for it."""

    def __init__(self, task: asyncio.Task[Any]) -> None:
        self.task = task
        self.waiters = 0


class _Scope:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.open = True
        self.results: dict[Hashable, Future[Any]] = {}
        self.shared: dict[Hashable, _Shared] = {}


_current: ContextVar[_Scope | None] = ContextVar("velopt_request_scope", default=None)
# An event loop holds its tasks only weakly; abandoned ones must live until they have ended.
_ending: set[asyncio.Task[Any]] = set()


@contextmanager
def request_scope() -> Iterator[None]:
    """Begin a new, empty memory for the functions marked with :func:`memo`.

    Tasks started inside, and threads started with :func:`asyncio.to_thread` or with a copy of the
    context, use the same memory. Scopes can be nested: the inner one starts empty and the outer
    one continues after it. When the scope ends everything in it is dropped; a task that goes on
    after that calls its functions directly.
    """
    scope = _Scope()
    token = _current.set(scope)
    try:
        yield
    finally:
        _current.reset(token)
        with scope.lock:
            scope.open = False
            scope.results.clear()
            scope.shared.clear()


def memo(function: F) -> F:
    """Let ``function`` run once per scope for the same arguments.

    Works for plain and for ``async`` functions. The arguments must be hashable; arguments of
    different types, such as ``1`` and ``True``, are kept apart. Callers that ask while the first
    one still computes wait for its result. An exception reaches all of them and is not kept.
    Outside of a scope the function is called as if it were not marked.
    """
    if inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function):
        raise TypeError("a generator can be read only once, so it cannot be shared")
    if inspect.iscoroutinefunction(function):

        @functools.wraps(function)
        async def shared(*args: Any, **kwargs: Any) -> Any:
            scope = _current.get()
            if scope is None or not scope.open:
                return await function(*args, **kwargs)
            return await _join(scope, _key(function, args, kwargs), function, args, kwargs)

        return cast(F, shared)

    @functools.wraps(function)
    def kept(*args: Any, **kwargs: Any) -> Any:
        scope = _current.get()
        if scope is None or not scope.open:
            return function(*args, **kwargs)
        return _once(scope, _key(function, args, kwargs), function, args, kwargs)

    return cast(F, kept)


def _key(function: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> Hashable:
    names = tuple(sorted(kwargs))
    values = (*args, *(kwargs[name] for name in names))
    return function, len(args), names, values, tuple(map(type, values))


def _once(
    scope: _Scope,
    key: Hashable,
    function: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> Any:
    """For plain functions: the first thread computes, others wait for it."""
    with scope.lock:
        future = scope.results.get(key)
        first = future is None
        if future is None:
            future = Future()
            if scope.open:
                scope.results[key] = future
    if not first:
        return future.result()
    try:
        value = function(*args, **kwargs)
    except BaseException as error:
        with scope.lock:
            scope.results.pop(key, None)
        future.set_exception(error)
        raise
    future.set_result(value)
    return value


async def _join(
    scope: _Scope,
    key: Hashable,
    function: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> Any:
    """For coroutine functions: the work is a task of its own, so that any caller may leave."""
    entry = scope.shared.get(key)
    if entry is None:
        entry = _Shared(asyncio.create_task(function(*args, **kwargs)))
        if scope.open and not _failed(entry.task):  # an eager task may have ended already
            scope.shared[key] = entry
        # Runs before the waiting callers do, so one that tries again at once starts new work.
        entry.task.add_done_callback(functools.partial(_forget_failed, scope, key, entry))
    entry.waiters += 1
    try:
        await asyncio.wait({entry.task})
    finally:
        entry.waiters -= 1
        if entry.waiters == 0 and not entry.task.done():
            _forget(scope, key, entry)  # first, so that nobody joins work that is being cancelled
            _ending.add(entry.task)
            entry.task.add_done_callback(_ending.discard)
            entry.task.cancel()
    return entry.task.result()


def _failed(task: asyncio.Task[Any]) -> bool:
    return task.done() and (task.cancelled() or task.exception() is not None)


def _forget_failed(scope: _Scope, key: Hashable, entry: _Shared, task: asyncio.Task[Any]) -> None:
    if _failed(task):
        _forget(scope, key, entry)


def _forget(scope: _Scope, key: Hashable, entry: _Shared) -> None:
    if scope.shared.get(key) is entry:
        del scope.shared[key]
