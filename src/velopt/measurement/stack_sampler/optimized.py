"""See where a running program spends its time, without touching its code.

Timers answer for the functions that somebody suspected. The others stay invisible. Here a thread
looks at the stacks of all other threads many times a second. A function that is found at work in a
third of the looks takes about a third of the time, whether anybody thought of it or not. Threads
that only wait are counted apart, or a pool of sleeping workers would hide everything else.
"""

from __future__ import annotations

import os.path
import random
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import FrameType

Key = tuple[str, str, int]

#: Functions of the standard library in which a thread waits: (file name, function).
WAITING = frozenset(
    {
        ("threading.py", "wait"),
        ("threading.py", "join"),
        ("threading.py", "_wait_for_tstate_lock"),
        ("selectors.py", "select"),
        ("selectors.py", "_select"),
        ("windows_events.py", "_poll"),
        ("thread.py", "_worker"),
        ("socket.py", "accept"),
        ("socket.py", "readinto"),
        ("subprocess.py", "_wait"),
        ("subprocess.py", "_try_wait"),
        ("connection.py", "_recv"),
        ("connection.py", "_recv_bytes"),
        ("connection.py", "wait"),
    }
)
_OTHER: Key = ("(other functions)", "", 0)


def is_waiting(frame: FrameType) -> bool:
    """Whether the innermost frame of a thread is one of the known places to wait."""
    code = frame.f_code
    return (os.path.basename(code.co_filename), code.co_name) in WAITING


@dataclass(frozen=True)
class FunctionShare:
    """``own`` is the share of busy samples in which the function itself was running.

    ``inclusive`` also counts samples in which something it had called was running.
    """

    name: str
    file: str
    line: int
    own: float
    inclusive: float


@dataclass(frozen=True)
class StackReport:
    """``busy`` and ``idle`` count stacks seen at work and waiting, over all threads."""

    busy: int
    idle: int
    functions: tuple[FunctionShare, ...]  #: the largest ``own`` first

    def of(self, name: str) -> FunctionShare | None:
        """The function with this qualified name, or ``None`` if it was never seen."""
        return next((share for share in self.functions if share.name == name), None)


class StackSampler:
    """``with StackSampler() as sampler: ...``, then ``sampler.report()``.

    Looks every ``interval`` seconds on average; the pauses vary, or work that repeats in the same
    rhythm would always be met at the same point. The sampling thread and stacks for which
    ``waiting(innermost_frame)`` holds are left out. At most ``max_functions`` functions are kept,
    the rest is counted together, and only the ``depth`` innermost calls of a stack are read.

    ``start``, ``stop`` and ``report`` may be called from any thread. Figures are added up over
    several starts.
    """

    def __init__(
        self,
        *,
        interval: float = 0.005,
        depth: int = 200,
        max_functions: int = 5_000,
        waiting: Callable[[FrameType], bool] = is_waiting,
        frames: Callable[[], Mapping[int, FrameType]] = sys._current_frames,
    ) -> None:
        if not interval > 0 or depth < 1 or max_functions < 1:
            raise ValueError("interval must be above 0, depth and max_functions at least 1")
        self._interval, self._depth, self._most = interval, depth, max_functions
        self._waiting, self._frames = waiting, frames
        self._counts: dict[Key, list[int]] = {}  # function -> [own, inclusive]
        self._busy = self._idle = 0
        self._lock = threading.Lock()
        self._ended = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Begin to sample. ``RuntimeError`` if it already does."""
        with self._lock:
            if self._thread is not None:
                raise RuntimeError("the sampler is already running")
            self._ended.clear()
            self._thread = threading.Thread(target=self._watch, name="stack-sampler", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """End the sampling thread and wait for it. May be repeated."""
        with self._lock:
            thread, self._thread = self._thread, None
        if thread is not None:
            self._ended.set()
            thread.join()

    def sample(self) -> None:
        """Take one look now, at all threads but the calling one."""
        here = threading.get_ident()
        stacks = [self._read(f) for ident, f in self._frames().items() if ident != here]
        with self._lock:
            for stack in stacks:
                if not stack:
                    self._idle += 1
                    continue
                self._busy += 1
                known = [self._known(key) for key in stack]
                self._counts[known[0]][0] += 1
                for key in set(known):  # a function that calls itself is there once
                    self._counts[key][1] += 1

    def report(self) -> StackReport:
        """What was seen so far. May be called while sampling goes on."""
        with self._lock:
            busy, idle = self._busy, self._idle
            counts = [(key, own, total) for key, (own, total) in self._counts.items()]
        counts.sort(key=lambda item: (-item[1], -item[2], item[0]))
        shares = (FunctionShare(*key, own / busy, total / busy) for key, own, total in counts)
        return StackReport(busy, idle, tuple(shares))

    def _read(self, frame: FrameType | None) -> list[Key]:
        """The functions of a stack, innermost first; none if the thread is waiting."""
        if frame is None or self._waiting(frame):
            return []
        stack: list[Key] = []
        while frame is not None and len(stack) < self._depth:
            code = frame.f_code
            stack.append((code.co_qualname, code.co_filename, code.co_firstlineno))
            frame = frame.f_back
        return stack

    def _known(self, key: Key) -> Key:
        if key not in self._counts:
            if len(self._counts) >= self._most:
                key = _OTHER
            self._counts.setdefault(key, [0, 0])
        return key

    def _watch(self) -> None:
        vary = random.Random().uniform
        while not self._ended.wait(self._interval * vary(0.5, 1.5)):
            self.sample()

    def __enter__(self) -> StackSampler:
        self.start()
        return self

    def __exit__(self, *error: object) -> None:
        self.stop()
