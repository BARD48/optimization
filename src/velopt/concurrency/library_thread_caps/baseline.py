"""The usual way: start the children with the environment as it is."""

from __future__ import annotations

import os
from collections.abc import Mapping


def child_environment(
    processes: int, *, cores: int | None = None, base: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Nothing in it tells a library about the other processes, so each takes all the cores."""
    return dict(os.environ if base is None else base)
