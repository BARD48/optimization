"""Keep to a quota of calls per window, in order, instead of being refused."""

from velopt.concurrency.rate_window.optimized import MinuteQuota, QuotaRefused

__all__ = ["MinuteQuota", "QuotaRefused"]
