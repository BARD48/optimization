"""The class of a piece of work travels with it to everything done on its behalf."""

from velopt.concurrency.inherited_priority.optimized import (
    DEFAULT_CLASS,
    WorkClass,
    carry,
    current_class,
    pack_class,
    unpack_class,
    work_class,
)

__all__ = [
    "DEFAULT_CLASS",
    "WorkClass",
    "carry",
    "current_class",
    "pack_class",
    "unpack_class",
    "work_class",
]
