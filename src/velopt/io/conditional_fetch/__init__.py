"""Ask the server whether a page changed, and download it only if it did."""

from velopt.io.conditional_fetch.optimized import (
    ConditionalFetcher,
    Fetched,
    FetchError,
    HttpAnswer,
)

__all__ = ["ConditionalFetcher", "FetchError", "Fetched", "HttpAnswer"]
