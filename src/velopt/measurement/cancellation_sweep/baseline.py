"""The usual way: one test that cancels the operation at one moment."""

from __future__ import annotations

import asyncio
import inspect

from velopt.measurement.cancellation_sweep.optimized import Trial


async def cancel_once_after(trial: Trial, *, turns: int = 1) -> list[str]:
    """Let ``turns`` turns pass, cancel, wait, and report what the check of the trial finds."""
    task = asyncio.create_task(trial.operation())
    for _ in range(turns):
        await asyncio.sleep(0)
    task.cancel()
    await asyncio.wait({task}, timeout=5.0)
    found = trial.check()
    if inspect.isawaitable(found):
        found = await found
    return [str(line) for line in found] if isinstance(found, list | tuple) else []
