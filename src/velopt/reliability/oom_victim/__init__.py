"""Heavy children offer themselves when memory runs out, and the parent starts them again."""

from velopt.reliability.oom_victim.optimized import (
    ExpendableLost,
    prefer_as_victim,
    run_expendable,
    spawn_expendable,
    was_killed,
)

__all__ = [
    "ExpendableLost",
    "prefer_as_victim",
    "run_expendable",
    "spawn_expendable",
    "was_killed",
]
