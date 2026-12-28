"""Fold the array of each row inside that row, instead of exploding and regrouping all of them."""

from velopt.database.row_local_aggregation.optimized import sum_in_row

__all__ = ["sum_in_row"]
