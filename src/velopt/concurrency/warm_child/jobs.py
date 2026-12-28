"""Functions that the example, the benchmark and the README run in the child process."""

from __future__ import annotations

import os
import time
from collections import Counter
from typing import Any


def word_counts(value: Any, data: bytes) -> tuple[Any, bytes]:
    """The ``value["top"]`` most frequent words of a UTF-8 text, and the text in capitals."""
    counted = Counter(data.decode().split())
    ranked = sorted(counted.items(), key=lambda pair: (-pair[1], pair[0]))
    return ranked[: value["top"]], data.decode().upper().encode()


def misbehave(value: Any, data: bytes) -> tuple[Any, bytes]:
    """Does what it is told: ``"raise"``, ``"crash"``, ``"hang"``, or returns its process id."""
    if value == "raise":
        raise ValueError("told to raise")
    if value == "crash":
        os._exit(3)
    if value == "hang":
        time.sleep(60)
    return os.getpid(), data
