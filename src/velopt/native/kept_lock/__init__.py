"""Bind tiny native functions so that they keep the interpreter's lock."""

from velopt.native.kept_lock.optimized import keep_lock

__all__ = ["keep_lock"]
