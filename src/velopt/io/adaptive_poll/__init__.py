"""Poll often while something happens, seldom while nothing does, and not at all unwatched."""

from velopt.io.adaptive_poll.optimized import Poller, PollSchedule

__all__ = ["PollSchedule", "Poller"]
