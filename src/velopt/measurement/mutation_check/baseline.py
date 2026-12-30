"""The usual way: the test passes, so it is believed to be a good one."""

from __future__ import annotations

import importlib
from typing import Any


def passes(check: str) -> bool:
    """Run ``"module:function"`` once, here, on the code as it is."""
    module, _, name = check.partition(":")
    function: Any = getattr(importlib.import_module(module), name)
    try:
        return function() is not False
    except Exception:
        return False
