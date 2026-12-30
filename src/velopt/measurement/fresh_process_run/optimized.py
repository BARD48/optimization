"""Run a function once in a new process and report its result, its time and its peak memory.

In a process that stays, the second run finds full caches, loaded modules, a heap that has grown
and a peak that belongs to the first. A new process has none of that. This file is also the
program of the child: it is started with a folder that holds the call, and leaves the answer there.
"""

from __future__ import annotations

import contextlib
import importlib
import os
import pickle
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Generic, TypeVar

R = TypeVar("R")

#: How much of what the child printed is kept.
OUTPUT_TAIL = 8 * 1024


@dataclass(frozen=True)
class FreshRun(Generic[R]):
    """``value`` is what the function returned. The times cover only its call.

    ``peak_rss`` is the most resident memory of the process until the function returned, and
    ``peak_before`` until it was called: the interpreter and the modules. In bytes, ``None`` if
    the system does not tell. ``output`` is the end of what the function printed.
    """

    value: R
    seconds: float
    cpu_seconds: float
    peak_rss: int | None
    peak_before: int | None
    output: str = ""


class FreshRunFailed(RuntimeError):
    """The function raised, or its process ended without an answer.

    ``error`` is the name of the exception in the child, if there was one, and ``details`` its
    traceback, or else the end of what the child printed. They are also part of the message.
    """

    def __init__(self, message: str, error: str | None = None, details: str = "") -> None:
        super().__init__(message)
        self.error, self.details = error, details
        if details:
            self.add_note(f"in the child process:\n{details}")


class FreshRunTimeout(FreshRunFailed, TimeoutError):
    """The child was still running after ``timeout`` seconds and has been ended."""


def _address(function: Callable[..., Any]) -> tuple[str, str]:
    """Module and name under which a new process finds ``function``."""
    module = getattr(function, "__module__", None)
    name = getattr(function, "__qualname__", None)
    if not isinstance(module, str) or not isinstance(name, str):
        raise ValueError(f"{function!r} has no name that a new process could import")
    if module == "__main__":
        raise ValueError(f"{name} belongs to the running script; move it to a module of its own")
    if "<" in name:
        raise ValueError(f"{module}.{name} is made inside a function; define it in its module")
    try:
        found = _find(module, name)
    except (ImportError, AttributeError):
        found = None
    if found is not function:
        raise ValueError(f"{module}.{name} is not {function!r}: a new process would not find it")
    return module, name


def _find(module: str, name: str) -> Any:
    found: Any = importlib.import_module(module)
    for part in name.split("."):
        found = getattr(found, part)
    return found


def run_fresh(
    function: Callable[..., R],
    args: Sequence[Any] = (),
    kwargs: Mapping[str, Any] | None = None,
    *,
    timeout: float = 60.0,
) -> FreshRun[R]:
    """Call ``function(*args, **kwargs)`` in a new process and wait for it.

    The function must be importable by name (``ValueError`` if not), and its arguments and result
    must work with pickle. Raises :class:`FreshRunFailed` with the child's traceback, or
    :class:`FreshRunTimeout`. The child does not outlive the call, nor this process. Safe to call
    from several threads; then the runs share the machine and disturb each other's times.
    """
    if not timeout > 0:
        raise ValueError("timeout must be above 0")
    module, name = _address(function)
    try:
        call = pickle.dumps((module, name, tuple(args), dict(kwargs or {})))
    except Exception as error:
        raise ValueError(f"the arguments of {name} cannot be sent: {error}") from error
    with tempfile.TemporaryDirectory(prefix="fresh-run-", ignore_cleanup_errors=True) as folder:
        (Path(folder) / "call").write_bytes(pickle.dumps((sys.path, call)))
        code = _run_child(folder, timeout)
        output = _tail(Path(folder) / "output")
        if code is None:
            raise FreshRunTimeout(f"{name} was ended after {timeout:g} s", details=output)
        try:
            answer = pickle.loads((Path(folder) / "answer").read_bytes())
        except FileNotFoundError:
            raise FreshRunFailed(
                f"{name}: the process ended with code {code} and no answer", details=output
            ) from None
    if answer[0] == "failed":
        _, stage, error_name, message, details = answer
        raise FreshRunFailed(f"{name}: {stage}: {message}", error_name, details)
    _, value, seconds, cpu_seconds, peak_rss, peak_before = answer
    return FreshRun(value, seconds, cpu_seconds, peak_rss, peak_before, output)


def _run_child(folder: str, timeout: float) -> int | None:
    """The exit code, or ``None`` if the child had to be ended."""
    # -P keeps the folder of this file out of the child's import path.
    command = [sys.executable, "-P", os.path.abspath(__file__), folder]
    with open(Path(folder) / "output", "wb") as output:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,  # stays open: when it closes, the child knows we are gone
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    try:
        return process.wait(timeout)
    except subprocess.TimeoutExpired:
        return None
    finally:
        if process.poll() is None:
            _end_tree(process)
        if process.stdin:
            process.stdin.close()


def _end_tree(process: subprocess.Popen[bytes]) -> None:
    """End the child and what it has started."""
    if sys.platform == "win32":
        with contextlib.suppress(OSError):
            ask = ["taskkill", "/F", "/T", "/PID", str(process.pid)]
            subprocess.run(ask, capture_output=True, check=False)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.kill()
    process.wait()


def _tail(path: Path) -> str:
    with open(path, "rb") as file:
        size = file.seek(0, os.SEEK_END)
        file.seek(max(0, size - OUTPUT_TAIL))
        return file.read().decode(errors="replace").strip()


# From here on: the child.


def _peak_rss() -> int | None:
    if sys.platform.startswith("linux"):
        # Not getrusage: its maximum also holds what the parent had when it started this process.
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
        return None
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = (
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("highest", ctypes.c_size_t),
                ("others", ctypes.c_size_t * 7),
            )

        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        ask = kernel.K32GetProcessMemoryInfo
        ask.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        counters = Counters(cb=ctypes.sizeof(Counters))
        done = ask(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.highest if done else None
    import resource

    highest = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return highest if sys.platform == "darwin" else highest * 1024


def _end_with_parent(line: int) -> None:
    """Wait until the parent closes its end of the pipe, also by dying, and stop everything."""
    os.read(line, 1)
    if sys.platform != "win32":
        os.killpg(0, signal.SIGKILL)
    os._exit(1)


def _child(folder: Path) -> None:
    line = os.dup(0)  # the function itself gets an empty standard input
    empty = os.open(os.devnull, os.O_RDONLY)
    os.dup2(empty, 0)
    os.close(empty)
    threading.Thread(target=_end_with_parent, args=(line,), daemon=True).start()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")  # type: ignore[union-attr]
    stage = "it cannot be loaded there"
    answer: tuple[Any, ...]
    try:
        path, call = pickle.loads((folder / "call").read_bytes())
        sys.path[:] = path
        module, name, args, kwargs = pickle.loads(call)
        function = _find(module, name)
        stage = "it raised"
        before = _peak_rss()
        cpu, start = time.process_time(), time.perf_counter()
        value = function(*args, **kwargs)
        seconds, cpu = time.perf_counter() - start, time.process_time() - cpu
        peak = _peak_rss()
        stage = "its result cannot be sent back"
        body = pickle.dumps(("done", value, seconds, cpu, peak, before))
    except BaseException as error:
        message = "".join(traceback.format_exception_only(error)).strip()
        answer = ("failed", stage, type(error).__name__, message, traceback.format_exc())
        body = pickle.dumps(answer)
    (folder / "unfinished").write_bytes(body)
    os.replace(folder / "unfinished", folder / "answer")


if __name__ == "__main__":
    _child(Path(sys.argv[1]))
