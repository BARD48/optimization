"""Bytecode made at build time and bound to the content of its source, so that starts are short."""

from velopt.reliability.precompiled_start.optimized import (
    CompileReport,
    compile_tree,
    stale_bytecode,
)

__all__ = ["CompileReport", "compile_tree", "stale_bytecode"]
