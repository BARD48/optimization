"""The usual way: the health check starts an interpreter and loads the application."""

from __future__ import annotations

import os
import subprocess
import sys

# The imports stand for an application; a real one loads far more.
CHECK = """
import asyncio, http.client, json, logging.config, os, sqlite3, sys, time, urllib.request
try:
    age = time.time() - os.stat(sys.argv[1]).st_mtime
except OSError:
    sys.exit(1)
sys.exit(not -5 <= age <= float(sys.argv[2]))
"""


def is_alive(path: str | os.PathLike[str], *, max_age: float) -> bool:
    command = [sys.executable, "-c", CHECK, os.fspath(path), str(max_age)]
    return subprocess.run(command, timeout=60, check=False).returncode == 0
