"""Choose between an index probe and an ordered scan by how common the term is."""

from velopt.indexing.selectivity_choice.optimized import AdaptiveLookup, NewestFound

__all__ = ["AdaptiveLookup", "NewestFound"]
