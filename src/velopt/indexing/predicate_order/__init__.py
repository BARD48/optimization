"""Ask the cheapest and most selective of several conditions first."""

from velopt.indexing.predicate_order.optimized import PredicateChain, cheapest_first

__all__ = ["PredicateChain", "cheapest_first"]
