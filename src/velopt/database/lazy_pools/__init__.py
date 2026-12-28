"""One pool per tenant, opened on first use and closed when nobody needs it."""

from velopt.database.lazy_pools.optimized import TenantPools, TooManyPools

__all__ = ["TenantPools", "TooManyPools"]
