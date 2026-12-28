"""Put a cheap condition an index can use beside a costly one it cannot look into."""

from velopt.database.implied_condition.optimized import NotImplied, check_implied, with_implied

__all__ = ["NotImplied", "check_implied", "with_implied"]
