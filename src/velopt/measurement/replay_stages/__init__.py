"""Tune the last stage of a pipeline on recorded outputs of the stages before it."""

from velopt.measurement.replay_stages.optimized import StageRecorder

__all__ = ["StageRecorder"]
