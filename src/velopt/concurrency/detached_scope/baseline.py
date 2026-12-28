"""The usual way: a task that is kept in a set. It carries the whole context of the request."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


def run_in_background(
    work: Coroutine[Any, Any, T], tasks: set[asyncio.Task[Any]]
) -> asyncio.Task[T]:
    task = asyncio.get_running_loop().create_task(work)
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return task
