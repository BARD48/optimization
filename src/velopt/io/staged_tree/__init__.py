"""Bring a tree of small files over in one stream and work on a local copy."""

from velopt.io.staged_tree.optimized import (
    DEFAULT_EXCLUDE,
    LeftOut,
    StagedTree,
    StageError,
    pack_tree,
    tree_for,
    unpack_tree,
)

__all__ = [
    "DEFAULT_EXCLUDE",
    "LeftOut",
    "StageError",
    "StagedTree",
    "pack_tree",
    "tree_for",
    "unpack_tree",
]
