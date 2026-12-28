"""The usual way: start the child like any other process and pass its death on as an error."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence


def run_child(command: Sequence[str], *, stdin: bytes = b"") -> bytes:
    """The output. ``subprocess.CalledProcessError`` for every return code but zero."""
    return subprocess.run(list(command), input=stdin, capture_output=True, check=True).stdout
