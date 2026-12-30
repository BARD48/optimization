"""Tiny calls alone and beside a busy Python thread, and one call that should not keep the lock."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.native.kept_lock import baseline, keep_lock
from velopt.native.kept_lock.example import C_LIBRARY

Bind = Callable[..., dict[str, Callable[..., Any]]]


@dataclass(frozen=True)
class Job:
    calls: int
    busy: bool
    sleep_seconds: float = 0.0


@dataclass(frozen=True)
class Done:
    total: int
    other_steps: int


def sleeper(bind: Bind, seconds: float) -> Callable[[], None]:
    """A call that blocks: ``Sleep`` on Windows, ``usleep`` elsewhere."""
    if sys.platform == "win32":
        kernel = ctypes.WinDLL("kernel32")
        sleep = bind(kernel, {"Sleep": ([ctypes.c_uint32], None)})["Sleep"]
        return lambda: sleep(int(seconds * 1000))
    usleep = bind(ctypes.CDLL(None), {"usleep": ([ctypes.c_uint], ctypes.c_int)})["usleep"]
    return lambda: usleep(int(seconds * 1_000_000))


@contextmanager
def _other_thread(wanted: bool) -> Iterator[list[int]]:
    """A thread of pure Python that wants the lock all the time."""
    steps, ended = [0], threading.Event()
    if not wanted:
        yield steps
        return

    def count() -> None:
        while not ended.is_set():
            steps[0] += 1

    thread = threading.Thread(target=count, daemon=True)
    thread.start()
    try:
        while not steps[0]:  # it must be counting before the calls are measured
            time.sleep(0.001)
        yield steps
    finally:
        ended.set()
        thread.join()


def _with(bind: Bind) -> Callable[[Job], Done]:
    def run(job: Job) -> Done:
        if job.sleep_seconds:
            wait = sleeper(bind, job.sleep_seconds)
        else:
            library = ctypes.CDLL(C_LIBRARY)
            absolute = bind(library, {"abs": ([ctypes.c_int], ctypes.c_int)})["abs"]
        total = 0
        with _other_thread(job.busy) as steps:
            before = steps[0]
            if job.sleep_seconds:
                for _ in range(job.calls):
                    wait()
                total = job.calls
            else:
                for number in range(-job.calls, 0):
                    total += absolute(number)
            other = steps[0] - before
        return Done(total, other)

    return run


SUITE = Suite(
    technique="native.kept_lock",
    variants=(
        Variant("lock released around each call", _with(baseline.bind)),
        Variant("lock kept", _with(keep_lock)),
    ),
    datasets={
        "small": lambda: Job(2_000, busy=False),
        "medium": lambda: Job(100_000, busy=False),
        "large": lambda: Job(200, busy=True),
        "blocking": lambda: Job(1, busy=True, sleep_seconds=0.03),
    },
    equivalent=lambda a, b: a.total == b.total,
    observe=lambda done: {"other_thread_steps": done.other_steps},
    notes="large and blocking run beside a busy thread; blocking is the harmful case: a kept lock"
    " stops that thread for the whole call",
)
