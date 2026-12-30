"""The usual way: a class whose instances carry their attributes in a dictionary."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Reading:
    sensor: str
    at: float
    value: float
    valid: bool = True

    def later_than(self, moment: float) -> bool:
        return self.at > moment
