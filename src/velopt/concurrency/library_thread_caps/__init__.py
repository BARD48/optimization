"""Share the cores of a host among processes whose libraries start threads of their own."""

from velopt.concurrency.library_thread_caps.optimized import (
    ThreadCaps,
    child_environment,
    thread_caps,
    usable_cores,
)

__all__ = ["ThreadCaps", "child_environment", "thread_caps", "usable_cores"]
