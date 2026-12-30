"""Cancel a task once and wait for its cleanup, instead of cancelling until it is gone."""

from velopt.concurrency.cancel_once.optimized import Stopped, stop_task

__all__ = ["Stopped", "stop_task"]
