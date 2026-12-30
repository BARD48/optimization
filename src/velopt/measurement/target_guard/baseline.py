"""The usual way: look for a local name in the address, and let a flag switch the check off."""

from __future__ import annotations

from velopt.measurement.target_guard.optimized import TargetRefused


def require_local(address: str, *, force: bool = False) -> str:
    """Return ``address`` when it looks local or ``force`` is set, and raise otherwise."""
    if force or "localhost" in address or "127.0.0.1" in address:
        return address
    raise TargetRefused(f"{address} is not local; use force to run anyway")
