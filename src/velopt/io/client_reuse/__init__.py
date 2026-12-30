"""Keep HTTP connections open and use them again, a bounded number per server and identity."""

from velopt.io.client_reuse.optimized import ConnectionPool, PoolResponse, PoolTimeout

__all__ = ["ConnectionPool", "PoolResponse", "PoolTimeout"]
