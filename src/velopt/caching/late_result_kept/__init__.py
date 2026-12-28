"""Finish and keep costly work although the caller who asked for it could not wait."""

from velopt.caching.late_result_kept.optimized import LateResults, WorkFailed

__all__ = ["LateResults", "WorkFailed"]
