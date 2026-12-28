"""Fetch the keys you need from a JSON column, not the whole document."""

from velopt.database.project_keys.optimized import NotSelected, Projection, select_json_keys

__all__ = ["NotSelected", "Projection", "select_json_keys"]
