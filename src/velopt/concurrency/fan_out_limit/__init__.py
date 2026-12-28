"""``asyncio.gather`` with a limit, a lazy input and an orderly end after a failure."""

from velopt.concurrency.fan_out_limit.optimized import gather_limited

__all__ = ["gather_limited"]
