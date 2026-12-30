"""The usual way: the child gets the environment as it is, and glibc as many arenas as it likes."""

from __future__ import annotations

import os
from collections.abc import Mapping


def plain_environment(environment: Mapping[str, str] | None = None) -> dict[str, str]:
    """A copy of ``environment``, by default that of this process."""
    return dict(os.environ if environment is None else environment)
