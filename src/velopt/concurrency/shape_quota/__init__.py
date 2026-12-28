"""A budget for each shape of address, so that one generator cannot eat the whole exploration."""

from velopt.concurrency.shape_quota.optimized import ShapeQuota, Verdict, shape_of

__all__ = ["ShapeQuota", "Verdict", "shape_of"]
