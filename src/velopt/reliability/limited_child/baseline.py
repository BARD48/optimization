"""The usual way: call the job inside the service."""

from __future__ import annotations

from collections.abc import Callable


def run_in_process(job: Callable[[bytes], bytes], data: bytes) -> bytes:
    """No start-up cost and no protection: its loops, its memory and its crashes are ours."""
    return job(data)
