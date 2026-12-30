"""Run small jobs in one child process that stays for the next one.

A process of its own keeps a crash, a leak or a hang away from the rest of the program, but
starting one for each job costs more than most jobs. Here the child is kept. It is replaced after
a number of jobs, when it holds too much memory, when a job takes too long and when it crashes.

The two talk over pipes: a header with two lengths, a JSON value, and raw bytes. No pickle, so
nothing that comes back from the child can run code here. The child runs this same file.
"""

from __future__ import annotations

import importlib
import json
import os
import signal
import struct
import subprocess
import sys
import threading
import time
from contextlib import suppress
from typing import Any, BinaryIO, NamedTuple, Self

_HEAD = struct.Struct(">QQ")


class WorkerError(RuntimeError):
    """A job has no result."""


class JobFailed(WorkerError):
    """The function raised an error, or it could not be imported."""


class WorkerCrashed(WorkerError):
    """The child ended in the middle of a job."""


class WorkerTimeout(WorkerError):
    """The job took too long, and its child was killed."""


class Reply(NamedTuple):
    """What the function returned."""

    value: Any
    data: bytes


def _frame(value: Any, data: bytes) -> bytes:
    text = json.dumps(value).encode()
    return b"".join((_HEAD.pack(len(text), len(data)), text, data))


def _receive(stream: BinaryIO) -> Reply:
    """Read one frame. ``EOFError`` if the other side is gone."""
    text_size, data_size = _HEAD.unpack(_exactly(stream, _HEAD.size))
    return Reply(json.loads(_exactly(stream, text_size)), _exactly(stream, data_size))


def _exactly(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) < size:
        raise EOFError
    return data


class _Child:
    """The process and what is known about it. Everything but ``process`` is guarded by a lock."""

    def __init__(self) -> None:
        # -P: the folder of this file does not become a place to import from.
        command = [sys.executable, "-P", os.path.abspath(__file__)]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.jobs = 0
        self.busy = False
        self.killed = False
        self.ended = False
        self.deadline = self.looks_again = float("inf")
        self.watcher: threading.Thread | None = None

    def exchange(self, message: bytes) -> Reply:
        assert self.process.stdin and self.process.stdout
        self.process.stdin.write(message)
        self.process.stdin.flush()
        return _receive(self.process.stdout)  # type: ignore[arg-type]

    def stop(self, *, kill: bool) -> None:
        """End the process and take back everything the system keeps for it."""
        assert self.process.stdin and self.process.stdout
        if kill:
            self.process.kill()
        with suppress(OSError):
            self.process.stdin.close()  # a healthy child that waits for work ends by itself
        try:
            self.process.wait(2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


class WarmWorker:
    """Calls a function in a child process that is started when needed and then kept.

    ``function`` is written ``"package.module:name"``. It is imported in the child, is called as
    ``function(value, data)`` with a JSON value and ``bytes``, and returns such a pair.

    One job runs at a time; more threads that call wait for their turn. Use several workers to run
    jobs side by side. Call :meth:`close`, or use ``with``. From asyncio:
    ``await asyncio.to_thread(worker.call, value, data)``.
    """

    def __init__(
        self,
        function: str,
        *,
        timeout: float = 30.0,
        idle: float = 60.0,
        max_jobs: int = 1000,
        max_memory: int | None = None,
    ) -> None:
        """``timeout``: seconds for a job, with the start of a child if one is needed.
        ``idle``: seconds without a job after which the child ends. ``max_jobs``, ``max_memory``:
        a child is replaced after that many jobs, or when it holds more bytes after a job."""
        if not all(part.strip() for part in (function.partition(":")[::2])):
            raise ValueError("function must look like 'package.module:name'")
        if timeout <= 0 or idle <= 0 or max_jobs < 1:
            raise ValueError("timeout > 0, idle > 0 and max_jobs >= 1 must hold")
        self._function, self._timeout, self._idle = function, timeout, idle
        self._max_jobs, self._max_memory = max_jobs, max_memory
        self._turn = threading.Lock()
        self._changed = threading.Condition()
        self._child: _Child | None = None
        self._closed = False
        #: How many children have been started so far.
        self.started = 0

    def call(self, value: Any = None, data: bytes = b"", *, timeout: float | None = None) -> Reply:
        """Run one job and return ``Reply(value, data)``.

        Raises :class:`JobFailed`, :class:`WorkerCrashed` or :class:`WorkerTimeout`. Each concerns
        this job only: the next call works, with a new child if necessary. Nothing is repeated.
        """
        message = _frame(value, data)  # a value that is not JSON fails before the child is touched
        limit = self._timeout if timeout is None else timeout
        with self._turn:
            child = self._begin(limit)
            try:
                if child.jobs == 0:
                    hello = {
                        "function": self._function,
                        "path": sys.path,
                        "memory": self._max_memory is not None,
                    }
                    self._check(child.exchange(_frame(hello, b"")))
                answer = child.exchange(message)
            except (OSError, EOFError):
                self._retire(child, kill=True)
                if child.killed:
                    raise WorkerTimeout(f"no answer after {limit:g} s") from None
                code = child.process.returncode
                raise WorkerCrashed(f"the child ended during the job, exit code {code}") from None
            except BaseException:
                self._retire(child, kill=True)  # an answer may still be on its way
                raise
            self._finish(child, answer.value.get("memory"))
            self._check(answer)
            return Reply(answer.value["value"], answer.data)

    @staticmethod
    def _check(answer: Reply) -> None:
        if "error" in answer.value:
            raise JobFailed(answer.value["error"])

    def _begin(self, limit: float) -> _Child:
        with self._changed:
            if self._closed:
                raise RuntimeError("closed")
            child = self._child
        if child is not None and child.process.poll() is not None:
            self._retire(child, kill=False)  # it died while nobody used it; no job is lost
        with self._changed:
            child = self._child
            if child is None:
                child = self._child = _Child()
                self.started += 1
                child.watcher = threading.Thread(target=self._watch, args=(child,), daemon=True)
                child.watcher.start()
            child.busy = True
            self._set_deadline(child, limit)
            return child

    def _finish(self, child: _Child, memory: int | None) -> None:
        with self._changed:
            child.busy = False
            child.jobs += 1
            self._set_deadline(child, self._idle)
            too_big = self._max_memory is not None and (memory or 0) > self._max_memory
            used_up = child.killed or child.jobs >= self._max_jobs or too_big
        if used_up:
            self._retire(child, kill=child.killed)

    def _set_deadline(self, child: _Child, seconds: float) -> None:
        child.deadline = time.monotonic() + seconds
        if child.deadline < child.looks_again:
            self._changed.notify_all()

    def _watch(self, child: _Child) -> None:
        """One thread for each child: ends it when a job takes too long or no job comes."""
        with self._changed:
            while not child.ended:
                left = child.deadline - time.monotonic()
                if left > 0:
                    child.looks_again = time.monotonic() + min(left, 3600)
                    self._changed.wait(min(left, 3600))
                elif child.busy:
                    child.killed = True
                    child.process.kill()  # the caller now reads the end of the pipe and cleans up
                    return
                else:
                    child.ended = True
                    self._child = None
                    child.stop(kill=False)

    def _retire(self, child: _Child, *, kill: bool) -> None:
        with self._changed:
            child.ended = True
            if self._child is child:
                self._child = None
            self._changed.notify_all()
        child.stop(kill=kill)
        if child.watcher is not None:
            child.watcher.join()

    def close(self) -> None:
        """Wait for the running job, then end the child. Later calls raise ``RuntimeError``."""
        with self._changed:
            self._closed = True
        with self._turn:
            child = self._child
            if child is not None:
                self._retire(child, kill=False)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _memory_held() -> int | None:
    """Bytes this process holds now; its peak where the system does not say (macOS)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in ("peak", "now", "a", "b", "c", "d", "committed", "peak_committed")
            ]

        counters = Counters(size=ctypes.sizeof(Counters))
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        done = kernel.K32GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.size
        )
        return int(counters.committed) if done else None
    try:
        with open("/proc/self/statm", encoding="ascii") as file:
            return int(file.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except OSError:
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024


def _serve() -> None:
    """The child: answer jobs until the pipe closes, which also happens when the parent dies."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C is for the parent to handle
    jobs, answers = os.fdopen(os.dup(0), "rb"), os.fdopen(os.dup(1), "wb")
    # Whatever the function prints goes to stderr, and it finds an empty stdin.
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)
    os.dup2(2, 1)

    function, measure = None, False
    while True:
        try:
            value, data = _receive(jobs)
        except EOFError:
            return
        try:
            if function is None:
                sys.path[:] = value["path"]
                module, _, name = value["function"].partition(":")
                function, measure = getattr(importlib.import_module(module), name), value["memory"]
                frame = _frame({}, b"")
            else:
                result, payload = function(value, data)
                memory = _memory_held() if measure else None
                frame = _frame({"value": result, "memory": memory}, payload)
        except Exception as error:
            frame = _frame({"error": f"{type(error).__name__}: {error}"}, b"")
        answers.write(frame)
        answers.flush()


if __name__ == "__main__":
    _serve()
