"""Run a program with limits on its time, memory and output, and say how it ended.

A parser that loops for ever, eats all memory or crashes takes the whole service down if it runs
inside it. In a child process it can only end itself. The child gets a deadline, a memory limit, a
cap on its output and an environment without secrets, and it is ended together with everything it
started.
"""

from __future__ import annotations

import contextlib
import ctypes
import enum
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import IO, Any

#: The only variables a child gets from the service. Everything else could be a secret.
KEPT_VARIABLES = (
    *("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC"),
    *("TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "TZ"),
)
#: How many bytes from the end of the error output are kept.
ERROR_TAIL = 16 * 1024

_PIECE = 64 * 1024
_NO_MEMORY = re.compile(rb"MemoryError|bad_alloc|[Cc]annot allocate memory|[Oo]ut of memory")


class ChildOutcome(enum.StrEnum):
    """Why the child ended. Only after ``OK`` can its output be trusted to be complete."""

    OK = "ok"
    FAILED = "failed"  # it ended itself with an error code; most likely the input is bad
    CRASHED = "crashed"  # it was ended by a fault, such as an invalid memory access
    TIMED_OUT = "timed out"
    OUT_OF_MEMORY = "out of memory"
    TOO_MUCH_OUTPUT = "too much output"


@dataclass(frozen=True)
class ChildResult:
    """``stderr`` is only the end of the error output. ``code`` is as in ``subprocess``."""

    outcome: ChildOutcome
    code: int
    stdout: bytes
    stderr: bytes
    seconds: float


if sys.platform == "win32":
    _KILL_ON_CLOSE, _JOB_MEMORY, _NO_FAULT_DIALOG = 0x2000, 0x200, 0x400
    _CREATE_SUSPENDED, _CREATE_NO_WINDOW = 0x4, 0x08000000
    _PORT_CLASS, _LIMIT_CLASS = 7, 9
    _MEMORY_MESSAGES = (9, 10)  # the limit of one process, the limit of the job

    class _Limits(ctypes.Structure):
        """``JOBOBJECT_EXTENDED_LIMIT_INFORMATION``"""

        _fields_ = (
            ("process_time", ctypes.c_int64),
            ("job_time", ctypes.c_int64),
            ("flags", ctypes.c_uint32),
            ("minimum_working_set", ctypes.c_size_t),
            ("maximum_working_set", ctypes.c_size_t),
            ("active_processes", ctypes.c_uint32),
            ("affinity", ctypes.c_size_t),
            ("priority_class", ctypes.c_uint32),
            ("scheduling_class", ctypes.c_uint32),
            ("io_counters", ctypes.c_uint64 * 6),
            ("process_memory", ctypes.c_size_t),
            ("job_memory", ctypes.c_size_t),
            ("peak_process_memory", ctypes.c_size_t),
            ("peak_job_memory", ctypes.c_size_t),
        )

    class _Port(ctypes.Structure):
        """``JOBOBJECT_ASSOCIATE_COMPLETION_PORT``"""

        _fields_ = (("key", ctypes.c_void_p), ("port", ctypes.c_void_p))

    def _system(name: str, result: Any, *arguments: Any, library: str = "kernel32") -> Any:
        function = getattr(ctypes.WinDLL(library, use_last_error=True), name)
        function.restype, function.argtypes = result, arguments
        return function

    def _checked(value: Any) -> Any:
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value

    class _Group:
        """The child and everything it starts: a Windows job object.

        The system itself ends the job when its last handle is closed, even if the service is
        killed. A port tells whether an allocation was ever refused.
        """

        def __init__(self, memory: int | None) -> None:
            handle, number = ctypes.c_void_p, ctypes.c_uint32
            self._close = _system("CloseHandle", ctypes.c_int, handle)
            self._end = _system("TerminateJobObject", ctypes.c_int, handle, number)
            self._handles: list[int] = []
            create = _system("CreateJobObjectW", handle, handle, ctypes.c_wchar_p)
            self._job = _checked(create(None, None))
            self._handles.append(self._job)
            try:
                open_port = _system(
                    "CreateIoCompletionPort", handle, handle, handle, handle, number
                )
                self._port = _checked(open_port(ctypes.c_void_p(-1), None, None, 1))
                self._handles.append(self._port)
                limits = _Limits(flags=_KILL_ON_CLOSE | _NO_FAULT_DIALOG)
                if memory is not None:
                    limits.flags |= _JOB_MEMORY
                    limits.job_memory = memory
                configure = _system(
                    "SetInformationJobObject", ctypes.c_int, handle, ctypes.c_int, handle, number
                )
                for kind, value in ((_LIMIT_CLASS, limits), (_PORT_CLASS, _Port(1, self._port))):
                    size = ctypes.sizeof(value)
                    _checked(configure(self._job, kind, ctypes.byref(value), size))
            except BaseException:
                self.close()
                raise

        def start(self, command: list[str], **options: Any) -> subprocess.Popen[bytes]:
            """The child is created asleep, put into the job, and only then woken up."""
            flags = _CREATE_SUSPENDED | _CREATE_NO_WINDOW
            process = subprocess.Popen(command, creationflags=flags, **options)
            try:
                handle = ctypes.c_void_p
                child = int(process._handle)  # type: ignore[attr-defined]
                assign = _system("AssignProcessToJobObject", ctypes.c_int, handle, handle)
                _checked(assign(self._job, child))
                resume = _system("NtResumeProcess", ctypes.c_long, handle, library="ntdll")
                if resume(child) != 0:
                    raise OSError("the child could not be woken up")
            except BaseException:
                process.kill()
                process.wait()
                raise
            return process

        def kill(self) -> None:
            if self._handles:
                self._end(self._job, 1)

        def memory_was_refused(self) -> bool:
            handle, number = ctypes.c_void_p, ctypes.c_uint32
            receive = _system(
                "GetQueuedCompletionStatus", ctypes.c_int, handle, handle, handle, handle, number
            )
            message, key, detail = number(), handle(), handle()
            arguments = [ctypes.byref(part) for part in (message, key, detail)]
            while receive(self._port, *arguments, 0):
                if message.value in _MEMORY_MESSAGES:
                    return True
            return False

        def close(self) -> None:
            while self._handles:
                self._close(self._handles.pop())

else:

    class _Group:
        """The child and everything it starts: a POSIX process group.

        A shell sets the limits and then turns into the program. Doing the same in a function
        between fork and exec could hang in a service that has threads.
        """

        def __init__(self, memory: int | None) -> None:
            if memory is not None and sys.platform == "darwin":
                raise NotImplementedError("macOS does not enforce a limit on memory")
            self._memory = memory
            self._leader: int | None = None

        def start(self, command: list[str], **options: Any) -> subprocess.Popen[bytes]:
            if self._memory is not None:
                program = shutil.which(command[0], path=options["env"].get("PATH"))
                if program is None:
                    raise FileNotFoundError(f"there is no program {command[0]!r}")
                limit = 'ulimit -c 0 && ulimit -v "$0" && exec "$@"'
                kib = str(max(1, self._memory // 1024))
                command = ["/bin/sh", "-c", limit, kib, program, *command[1:]]
            process = subprocess.Popen(command, start_new_session=True, **options)
            self._leader = process.pid
            return process

        def kill(self) -> None:
            if self._leader is not None:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self._leader, signal.SIGKILL)

        def memory_was_refused(self) -> bool:
            return False  # the system does not tell; see _judge

        def close(self) -> None:
            self.kill()
            self._leader = None


def _judge(code: int, errors: bytes, refused: bool) -> ChildOutcome:
    """The outcome of a child that ended by itself."""
    if code == 0:
        return ChildOutcome.OK
    if refused or _NO_MEMORY.search(errors.rstrip()[-300:]):
        return ChildOutcome.OUT_OF_MEMORY
    if sys.platform != "win32" and code == -signal.SIGKILL:
        return ChildOutcome.OUT_OF_MEMORY  # not killed from here: the system ran out of memory
    faulted = code < 0 or code >= 0xC0000000  # a signal, or a Windows exception code
    return ChildOutcome.CRASHED if faulted else ChildOutcome.FAILED


def run_limited(
    command: Sequence[str],
    *,
    seconds: float,
    stdin: bytes = b"",
    memory: int | None = None,
    max_output: int = 1024 * 1024,
    env: Mapping[str, str] | None = None,
    cwd: str | os.PathLike[str] | None = None,
) -> ChildResult:
    """Run ``command`` and wait for its end, for at most ``seconds``.

    ``memory`` limits the bytes the child may allocate: on Windows all its processes together, on
    Linux the address space of each single process. macOS enforces no such limit, so there
    ``NotImplementedError`` is raised instead of pretending. More than ``max_output`` bytes on
    the standard output end the child. ``env`` is added to :data:`KEPT_VARIABLES`; nothing else is
    passed on. ``command[0]`` is a name on the ``PATH`` or an absolute path; there is no shell.

    When the function returns or raises, the child and the processes it started are ended. Errors
    are raised only about the start: ``OSError`` if the program cannot be started, ``ValueError``
    for impossible limits. Everything later is an outcome.

    Safe to call from any thread. It blocks; in a coroutine use ``asyncio.to_thread``.
    """
    if not command or seconds <= 0 or max_output < 0 or (memory is not None and memory <= 0):
        raise ValueError("a command and positive limits are needed")
    variables = {name: os.environ[name] for name in KEPT_VARIABLES if name in os.environ}
    output, errors = bytearray(), bytearray()
    too_much = threading.Event()
    group = _Group(memory)

    def feed(pipe: IO[bytes]) -> None:
        with contextlib.suppress(OSError), pipe:  # the child may end without reading it all
            rest = memoryview(stdin)
            while rest:
                rest = rest[pipe.write(rest[:_PIECE]) :]

    def collect_output(pipe: IO[bytes]) -> None:
        with pipe:
            while piece := pipe.read(_PIECE):
                room = max_output - len(output)
                output.extend(piece[:room])
                if len(piece) > room:
                    too_much.set()
                    group.kill()
                    return

    def collect_errors(pipe: IO[bytes]) -> None:
        with pipe:
            while piece := pipe.read(_PIECE):
                errors.extend(piece)
                del errors[:-ERROR_TAIL]

    try:
        start = time.monotonic()
        process = group.start(
            list(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            env={**variables, **(env or {})},
            cwd=cwd,
        )
        jobs = (
            (feed, process.stdin),
            (collect_output, process.stdout),
            (collect_errors, process.stderr),
        )
        threads = [threading.Thread(target=job, args=(pipe,), daemon=True) for job, pipe in jobs]
        for thread in threads:
            thread.start()
        in_time = True
        try:
            process.wait(seconds)
        except subprocess.TimeoutExpired:
            in_time = False
        finally:
            group.kill()  # also what a child that ended normally has left behind
            process.wait()
        for thread in threads:
            thread.join(5)
        refused = group.memory_was_refused()
        taken = time.monotonic() - start
    finally:
        group.close()
    if too_much.is_set():
        outcome = ChildOutcome.TOO_MUCH_OUTPUT
    elif not in_time:
        outcome = ChildOutcome.TIMED_OUT
    else:
        outcome = _judge(process.returncode, bytes(errors), refused)
    return ChildResult(outcome, process.returncode, bytes(output), bytes(errors), taken)
