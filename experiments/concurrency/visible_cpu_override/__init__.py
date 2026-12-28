"""Tell a program that it has fewer processors than the machine shows."""

from experiments.concurrency.visible_cpu_override.optimized import (
    override_visible_cpus,
    processor_quota,
)

__all__ = ["override_visible_cpus", "processor_quota"]
