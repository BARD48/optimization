"""The usual way: the generated schema is sent as it is."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any


def prune_schema(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Return a full copy: titles, examples and unused definitions included."""
    return copy.deepcopy(dict(schema))
