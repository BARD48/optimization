"""Which function holds up the event loop: a second thread looks while it happens."""

from velopt.measurement.stall_sampler.optimized import StallSampler, StallSite

__all__ = ["StallSampler", "StallSite"]
