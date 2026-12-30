"""Measure an import where it really happens: in an interpreter that has not loaded it yet.

Inside a running program an import is free, because the module and most of what it needs are there
already. The price is paid at start-up, by every worker, command and test run. So each measurement
starts a new interpreter, imports one module there, and takes off what the empty interpreter needs.
"""

from __future__ import annotations

import os
import statistics
import subprocess
import sys
from dataclasses import dataclass

_MARK = "velopt-import-cost"

# Runs in the new interpreter. The clock and the count come first: reading the memory may itself
# import something, but the empty interpreter does the same, so that part cancels.
_CHILD = f"""
import sys, time
name = sys.argv[1]
before = len(sys.modules)
start = time.perf_counter()
if name:
    __import__(name)
seconds = time.perf_counter() - start
modules = len(sys.modules) - before
peak = -1
try:
    if sys.platform == "win32":
        import ctypes
        size = ctypes.sizeof(ctypes.c_size_t)
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        ask = kernel.K32GetProcessMemoryInfo
        ask.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
        counters = (ctypes.c_size_t * (8 // size + 8))()
        if ask(kernel.GetCurrentProcess(), counters, ctypes.sizeof(counters)):
            peak = counters[8 // size]
    elif sys.platform.startswith("linux"):
        with open("/proc/self/status") as status:
            for line in status:
                if line.startswith("VmHWM:"):
                    peak = int(line.split()[1]) * 1024
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak *= 1 if sys.platform == "darwin" else 1024
except Exception:
    peak = -1
print("\\n{_MARK}", seconds, modules, peak, file=sys.__stdout__, flush=True)
"""


@dataclass(frozen=True)
class ImportCost:
    """Beyond an empty interpreter. All figures are ``None`` when ``error`` says why it failed.

    ``modules`` counts everything that the import loaded, the module itself included.
    ``peak_bytes`` is also ``None`` where the system does not report a peak.
    """

    module: str
    seconds: float | None = None
    peak_bytes: int | None = None
    modules: int | None = None
    error: str | None = None


def _fresh(module: str, timeout: float) -> tuple[float, int, int] | str:
    """(seconds, modules, peak) from a new interpreter, or what went wrong."""
    try:
        done = subprocess.run(
            [sys.executable, "-c", _CHILD, module],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            env={**os.environ, "PYTHON_COLORS": "0"},  # the error is passed on as plain text
            check=False,
        )
    except subprocess.TimeoutExpired:
        return f"not imported within {timeout:g} s"
    for line in reversed(done.stdout.splitlines()):
        if line.startswith(_MARK):
            seconds, modules, peak = line.split()[1:]
            return float(seconds), int(modules), int(peak)
    said = done.stderr.strip().splitlines()
    return said[-1] if said else f"the interpreter ended with code {done.returncode}"


def import_cost(module: str, *, runs: int = 3, timeout: float = 60.0) -> ImportCost:
    """Import ``module`` in ``runs`` fresh interpreters and return the medians.

    An import that fails, never ends or ends the interpreter is reported in ``error`` and not
    raised. The child sees this process's environment (but no request for coloured tracebacks) and
    current folder, not its ``sys.path``.
    """
    if not all(part.isidentifier() for part in module.split(".")):
        raise ValueError(f"not a module name: {module!r}")
    if runs < 1 or timeout <= 0:
        raise ValueError("runs must be at least 1 and timeout positive")
    with_module: list[tuple[float, int, int]] = []
    empty: list[tuple[float, int, int]] = []
    for _ in range(runs):
        for name, found in ((module, with_module), ("", empty)):
            result = _fresh(name, timeout)
            if isinstance(result, str):
                return ImportCost(module, error=result)
            found.append(result)
    peak = None
    if min(result[2] for result in (*with_module, *empty)) >= 0:
        with_peak, empty_peak = (
            statistics.median(result[2] for result in group) for group in (with_module, empty)
        )
        peak = max(0, round(with_peak - empty_peak))
    return ImportCost(
        module=module,
        seconds=statistics.median(result[0] for result in with_module),
        peak_bytes=peak,
        modules=round(statistics.median(result[1] for result in with_module)),
    )
