"""Compute a value once per request, and forget it when the request ends."""

from velopt.caching.request_memo.optimized import memo, request_scope

__all__ = ["memo", "request_scope"]
