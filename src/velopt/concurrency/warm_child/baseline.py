"""The usual way: a new interpreter for every job."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from typing import Any

from velopt.concurrency.warm_child.optimized import (
    JobFailed,
    Reply,
    WorkerCrashed,
    WorkerTimeout,
)

_CHILD = """
import base64, importlib, json, sys
job = json.load(sys.stdin)
sys.path[:] = job["path"]
module, _, name = job["function"].partition(":")
try:
    function = getattr(importlib.import_module(module), name)
    value, data = function(job["value"], base64.b64decode(job["data"]))
    answer = {"value": value, "data": base64.b64encode(data).decode()}
except Exception as error:
    answer = {"error": f"{type(error).__name__}: {error}"}
print(json.dumps(answer))
"""


class ProcessPerJob:
    """Well isolated, and every job pays for the start of Python and its imports."""

    def __init__(self, function: str, *, timeout: float = 30.0) -> None:
        self._function, self._timeout = function, timeout

    def call(self, value: Any = None, data: bytes = b"") -> Reply:
        job = {
            "function": self._function,
            "path": sys.path,
            "value": value,
            "data": base64.b64encode(data).decode(),
        }
        command = [sys.executable, "-P", "-c", _CHILD]
        try:
            done = subprocess.run(
                command,
                input=json.dumps(job).encode(),
                stdout=subprocess.PIPE,
                timeout=self._timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise WorkerTimeout(f"no answer after {self._timeout:g} s") from None
        if done.returncode:
            raise WorkerCrashed(f"exit code {done.returncode}")
        answer = json.loads(done.stdout.splitlines()[-1])
        if "error" in answer:
            raise JobFailed(answer["error"])
        return Reply(answer["value"], base64.b64decode(answer["data"]))

    def __enter__(self) -> ProcessPerJob:
        return self

    def __exit__(self, *_: object) -> None:
        return None
