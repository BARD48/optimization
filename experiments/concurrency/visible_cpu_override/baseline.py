"""The usual way: the child gets the environment as it is and looks at the machine itself."""

from __future__ import annotations

import os
from collections.abc import Mapping


def same_environment(environment: Mapping[str, str] | None = None) -> dict[str, str]:
    return dict(os.environ if environment is None else environment)
