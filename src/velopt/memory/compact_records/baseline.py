"""The usual way: a list of the record objects themselves."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def plain_records(records: Iterable[Any]) -> list[Any]:
    return list(records)
