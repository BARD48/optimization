"""The usual script: collect samples in a list, and write the list when the run is over."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any


def run_soak(
    seconds: float,
    step: Callable[[], object],
    sample: Callable[[], Mapping[str, float]],
    path: str | os.PathLike[str],
    *,
    every: float = 10.0,
    clock: Callable[[], float] = time.monotonic,
) -> list[dict[str, Any]]:
    """Returns and writes the samples. An exception of ``step`` loses all of them."""
    began, due, samples = clock(), 0.0, []
    while (at := clock() - began) < seconds:
        if at >= due:
            samples.append({"at": at, "values": dict(sample())})
            due += every
        else:
            step()
    samples.append({"at": at, "values": dict(sample())})
    Path(path).write_text(json.dumps(samples), encoding="utf-8")
    return samples
