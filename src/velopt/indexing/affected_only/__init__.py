"""Run only the jobs that a change can break, and all of them when in doubt."""

from velopt.indexing.affected_only.optimized import DependencyMap, Selection, affected_jobs

__all__ = ["DependencyMap", "Selection", "affected_jobs"]
