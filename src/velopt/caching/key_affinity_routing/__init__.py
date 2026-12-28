"""Send requests for one key to one replica, without overloading it."""

from velopt.caching.key_affinity_routing.optimized import AffinityRouter, NoReplica, Route

__all__ = ["AffinityRouter", "NoReplica", "Route"]
