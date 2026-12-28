"""The usual way: whatever was computed goes into the shared cache."""

from __future__ import annotations


class AdmitAll:
    """The same method; nobody is asked for and nothing is remembered."""

    def admit(self, key: bytes | str, caller: bytes | str | None) -> bool:
        return True
