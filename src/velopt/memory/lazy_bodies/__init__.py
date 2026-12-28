"""List many large files by their metadata, and read a body when somebody opens it."""

from velopt.memory.lazy_bodies.optimized import BodyChanged, BodyInfo, LazyBodies

__all__ = ["BodyChanged", "BodyInfo", "LazyBodies"]
