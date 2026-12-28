"""An async producer, workers and a consumer, with a limit on what lies between them."""

from velopt.concurrency.bounded_pipeline.optimized import PipelineStats, run_pipeline

__all__ = ["PipelineStats", "run_pipeline"]
