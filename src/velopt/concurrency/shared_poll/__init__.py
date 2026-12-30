"""One poll of a source for everybody who watches it, and none while nobody does."""

from velopt.concurrency.shared_poll.optimized import PollFailed, SharedPoller, Watch

__all__ = ["PollFailed", "SharedPoller", "Watch"]
