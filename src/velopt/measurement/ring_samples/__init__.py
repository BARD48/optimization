"""A sampler whose own memory never grows: new samples exact, old ones folded together."""

from velopt.measurement.ring_samples.optimized import FoldedSample, RingSampler

__all__ = ["FoldedSample", "RingSampler"]
