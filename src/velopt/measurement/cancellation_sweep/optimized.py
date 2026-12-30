"""A test tool: cancel a task after one turn of the event loop, then after two, and so on.

Asynchronous code loses a resource, or leaves its state half set, when the cancellation arrives at
one particular ``await``, often inside a library. A test that cancels at one moment meets one of
them. This tool runs the operation again and again from a fresh state, moves the cancellation on
by one turn each time, and after every run asks the caller's check what is left.

A turn counts while something is ready to run. When all tasks wait for timers or input, the tool
stops turning and waits with them, so a long wait costs no turns. The arrival of what the operation
waits for counts as a turn of its own: at it the result is there, and the task has not yet taken
it.
"""

from __future__ import annotations

import asyncio
import inspect
import os
from collections.abc import Awaitable, Callable, Coroutine, Generator, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Literal

Ending = Literal["cancelled", "finished", "swallowed", "raised", "stuck", "stalled"]


class BaselineFailed(AssertionError):
    """The operation does not pass without a cancellation, so a sweep would mean nothing."""


class CancelSweepTooLong(RuntimeError):
    """The operation was still running after ``max_turns``; later points were not tried."""


@dataclass(frozen=True)
class Trial:
    """One run from a fresh state.

    ``operation()`` is the coroutine to cancel. ``check()`` looks at the state afterwards: it
    returns the broken invariants as texts (or nothing), or raises ``AssertionError``. It may be
    ``async``, for example to use the resource once more. ``close()`` throws the state away.
    """

    operation: Callable[[], Coroutine[Any, Any, object]]
    check: Callable[[], object]
    close: Callable[[], object] | None = None


@dataclass(frozen=True)
class SweptRun:
    """One run. ``turn``: after how many turns it was cancelled. ``again``: further turns until a
    second cancellation, if any. ``place``: the innermost frames where the task was suspended.
    """

    turn: int
    again: int | None
    place: str
    ending: Ending
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class LandingFailure:
    """Everything that went wrong when the cancellation landed at ``place``."""

    place: str
    turns: tuple[tuple[int, int | None], ...]
    problems: tuple[str, ...]


@dataclass(frozen=True)
class CancellationReport:
    runs: tuple[SweptRun, ...]

    @property
    def places(self) -> dict[str, int]:
        """Where the first cancellation landed, and in how many runs. Read it: a point that is
        not listed was not tried.
        """
        found: dict[str, int] = {}
        for run in self.runs:
            if run.place and run.again is None:
                found[run.place] = found.get(run.place, 0) + 1
        return found

    @property
    def failures(self) -> tuple[LandingFailure, ...]:
        """The failing runs, grouped by landing place, in the order first met."""
        grouped: dict[str, list[SweptRun]] = {}
        for run in self.runs:
            if run.problems:
                grouped.setdefault(run.place or "not cancelled", []).append(run)
        return tuple(
            LandingFailure(
                place,
                tuple((run.turn, run.again) for run in runs),
                tuple(dict.fromkeys(line for run in runs for line in run.problems)),
            )
            for place, runs in grouped.items()
        )

    @property
    def problems(self) -> tuple[str, ...]:
        """One line for each failing place. A test asserts that there is none."""
        return tuple(
            f"{failure.place}: {'; '.join(failure.problems)} "
            f"(turn {', '.join(str(turn) for turn, _ in failure.turns[:5])})"
            for failure in self.failures
        )


def _place(coroutine: object, depth: int) -> str:
    """The innermost ``depth`` frames of a suspended coroutine, innermost first."""
    frames: list[str] = []
    while coroutine is not None:
        for kind, inner in (("cr", "cr_await"), ("gi", "gi_yieldfrom"), ("ag", "ag_await")):
            frame = getattr(coroutine, f"{kind}_frame", None)
            if frame is not None:
                code = frame.f_code
                where = f"{os.path.basename(code.co_filename)}:{frame.f_lineno}"
                frames.append(f"{code.co_qualname} ({where})")
                coroutine = getattr(coroutine, inner, None)
                break
        else:
            break
    return " <- ".join(reversed(frames[-depth:])) or "a coroutine without frames"


class _Progress:
    """What the tool knows of one run: whether a task of it moved, and whether to cancel."""

    def __init__(self, depth: int) -> None:
        self.depth = depth
        self.moved = asyncio.Event()
        self.task: asyncio.Task[Any] | None = None
        self.armed = False  # cancel when what the operation waits for arrives
        self.arrived = False  # it arrived while the tool was waiting
        self.place = ""

    def cancel(self, operation: object) -> None:
        assert self.task is not None
        self.place = self.place or _place(operation, self.depth)
        self.task.cancel()


class _Watched(Coroutine[Any, Any, Any]):
    """A coroutine as its task sees it: the same one, with its steps noticed."""

    def __init__(self, inner: Coroutine[Any, Any, Any], progress: _Progress, main: bool) -> None:
        self.inner, self.progress, self.main = inner, progress, main
        self.waits_for: asyncio.Future[Any] | None = None
        self.__name__ = getattr(inner, "__name__", "coroutine")
        self.__qualname__ = getattr(inner, "__qualname__", "coroutine")

    def cancel(self) -> None:
        self.progress.cancel(self.inner)

    def send(self, value: Any) -> Any:
        return self._step(self.inner.send, value)

    def throw(self, *error: Any) -> Any:
        return self._step(self.inner.throw, *error)

    def close(self) -> None:
        self.inner.close()

    def __await__(self) -> Generator[Any, Any, Any]:
        return self.inner.__await__()

    def _step(self, resume: Callable[..., Any], *args: Any) -> Any:
        self.waits_for = None
        self.progress.moved.set()
        waits = resume(*args)
        if self.main and asyncio.isfuture(waits):
            # Registered before the task registers its own wake-up, so it runs before it.
            self.waits_for = waits
            waits.add_done_callback(self._arrived)
        return waits

    def _arrived(self, future: asyncio.Future[Any]) -> None:
        if future is not self.waits_for:
            return
        self.progress.arrived = True
        if self.progress.armed:
            self.progress.armed = False
            self.cancel()
        self.progress.moved.set()


@contextmanager
def _watching_new_tasks(progress: _Progress) -> Iterator[None]:
    """Notice the steps of tasks that the operation starts, unless the loop has a factory."""
    loop = asyncio.get_running_loop()
    if loop.get_task_factory() is not None:
        yield
        return

    def factory(loop: asyncio.AbstractEventLoop, coro: Any, **options: Any) -> asyncio.Task[Any]:
        return asyncio.Task(_Watched(coro, progress, main=False), loop=loop, **options)

    loop.set_task_factory(factory)
    try:
        yield
    finally:
        loop.set_task_factory(None)


async def _turns(
    operation: _Watched, count: int, time_limit: float
) -> Literal["due", "ended", "arrived", "stalled"]:
    """Let ``count`` turns pass. ``arrived``: the last one was an arrival, already cancelled."""
    progress = operation.progress
    task = progress.task
    assert task is not None
    # The loop's queue of what can run now. Without it, a hundred quiet turns have to tell.
    ready = getattr(asyncio.get_running_loop(), "_ready", None)
    turn = quiet = 0
    while turn < count:
        progress.moved.clear()
        await asyncio.sleep(0)
        if task.done():
            return "ended"
        turn += 1
        quiet = 0 if progress.moved.is_set() else quiet + 1
        idle = not ready if ready is not None else quiet >= 100
        if turn < count and idle:
            progress.moved.clear()
            progress.arrived = False
            progress.armed = last = turn + 1 == count
            try:
                async with asyncio.timeout(time_limit):
                    await progress.moved.wait()
            except TimeoutError:
                progress.armed = False
                return "stalled"
            if last and not progress.armed:
                return "arrived"
            progress.armed = False
            # An arrival is one turn, and the step that the task took after it another.
            turn += 2 if progress.arrived else 1
            quiet = 0
            if task.done():
                return "ended"
    return "due"


def _error(task: asyncio.Task[Any]) -> str | None:
    if task.cancelled():
        return None
    error = task.exception()
    return None if error is None else f"{type(error).__name__}: {error}".rstrip(": ")


async def _checked(trial: Trial, time_limit: float) -> list[str]:
    try:
        async with asyncio.timeout(time_limit):
            found = trial.check()
            if inspect.isawaitable(found):
                found = await found
    except TimeoutError:
        return [f"the check did not finish within {time_limit} s"]
    except AssertionError as error:
        return [f"check: {error}".rstrip(": ")]
    except Exception as error:
        return [f"check raised {type(error).__name__}: {error}".rstrip(": ")]
    if isinstance(found, str):
        return [found]
    return [str(line) for line in found] if isinstance(found, Iterable) else []


async def _left_over(before: set[asyncio.Task[Any]], time_limit: float) -> list[str]:
    """Tasks that the run started and that are still there. They are cancelled."""
    for _ in range(20):
        left = asyncio.all_tasks() - before
        if not left:
            return []
        await asyncio.sleep(0)
    names = sorted(getattr(task.get_coro(), "__qualname__", task.get_name()) for task in left)
    for task in left:
        task.cancel()
    await asyncio.wait(left, timeout=time_limit)
    return [f"task left over: {name}" for name in names]


async def sweep_cancellations(
    make: Callable[[], Trial | Awaitable[Trial]],
    *,
    cancel_again: bool = False,
    repeats: int = 1,
    max_turns: int = 1000,
    time_limit: float = 5.0,
    depth: int = 3,
) -> CancellationReport:
    """Run ``make()``'s operation once without and then with a cancellation at each turn.

    ``make`` is called for every run and must build a state that shares nothing with earlier ones.
    The first run is not cancelled and must end without an error and pass its check, else
    :class:`BaselineFailed`. The sweep ends with the first turn count at which the operation ended
    before the cancellation in all ``repeats``. :class:`CancelSweepTooLong` beyond ``max_turns``.

    A run fails if the check reports something, if a task it started is left over, if the
    cancellation was swallowed or turned into another error, or if the operation did not end
    within ``time_limit`` seconds. With ``cancel_again`` each point is also tried with a second
    cancellation 1, 2, ... turns after the first, that is, during the cleanup.

    While a run lasts, a task factory of the loop notices the steps of new tasks.

    Use real or virtual time, but one event loop. Cancelling the sweep cancels the running trial.
    """
    if repeats < 1 or max_turns < 1 or depth < 1 or time_limit <= 0:
        raise ValueError("repeats, max_turns and depth from 1, time_limit above 0")

    async def one(turn: int | None, again: int | None) -> tuple[SweptRun | None, bool]:
        """One run, and whether its last cancellation arrived before the operation ended."""
        trial = make()
        if inspect.isawaitable(trial):
            trial = await trial
        before = asyncio.all_tasks()
        progress = _Progress(depth)
        watched = _Watched(trial.operation(), progress, main=True)
        task = progress.task = asyncio.Task(watched)
        problems: list[str] = []
        stalled = arrived = False
        with _watching_new_tasks(progress):
            try:
                if turn is None:
                    await asyncio.wait({task}, timeout=time_limit)
                    stalled = not task.done()
                else:
                    state = await _turns(watched, turn, time_limit)
                    if state == "due":
                        watched.cancel()
                    stalled = state == "stalled"
                    arrived = state in ("due", "arrived")
                    if arrived and again is not None:
                        state = await _turns(watched, again, time_limit)
                        if state == "due":
                            watched.cancel()
                        stalled = state == "stalled"
                        arrived = state in ("due", "arrived")
                requested = bool(progress.place)
                if stalled:
                    watched.cancel()
                    problems.append(f"did not move for {time_limit} s")
                await asyncio.wait({task}, timeout=time_limit)
                if not task.done():
                    problems.append(f"did not end within {time_limit} s of the cancellation")
                    watched.cancel()
                    await asyncio.wait({task}, timeout=time_limit)
            finally:
                if not task.done():
                    task.cancel()
        ending: Ending
        if not task.done():
            ending = "stuck"
        elif stalled:
            ending = "stalled"
            _error(task)
        elif task.cancelled():
            ending = "cancelled"
            if not requested:
                problems.append("raised CancelledError although nobody cancelled it")
        elif (error := _error(task)) is not None:
            ending = "raised" if requested else "finished"
            problems.append(f"{'after a cancellation ' if requested else ''}raised {error}")
        else:
            ending = "swallowed" if requested else "finished"
            if requested:
                problems.append("swallowed the cancellation and returned normally")
        problems += await _left_over(before | {task}, time_limit)
        problems += await _checked(trial, time_limit)
        if trial.close is not None:
            closed = trial.close()
            if inspect.isawaitable(closed):
                await closed
        place = progress.place
        run = SweptRun(turn or 0, again, place, ending, tuple(problems))
        return run, arrived or (turn is not None and ending == "stalled")

    first, _ = await one(None, None)
    assert first is not None
    if first.problems:
        raise BaselineFailed("; ".join(first.problems))

    runs: list[SweptRun] = []
    for turn in range(1, max_turns + 1):
        any_arrived = False
        for _ in range(repeats):
            run, arrived = await one(turn, None)
            assert run is not None
            runs.append(run)
            any_arrived = any_arrived or arrived
            if not (arrived and cancel_again):
                continue
            for again in range(1, max_turns + 1):
                second, arrived_again = await one(turn, again)
                assert second is not None
                if not arrived_again:
                    break
                runs.append(second)
            else:
                raise CancelSweepTooLong(f"the cleanup took more than {max_turns} turns")
        if not any_arrived:
            return CancellationReport(tuple(runs))
    raise CancelSweepTooLong(f"the operation took more than {max_turns} turns")
