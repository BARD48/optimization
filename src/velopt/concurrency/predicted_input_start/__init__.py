"""Start costly work on the probable input and keep it only if the final input is the same."""

from velopt.concurrency.predicted_input_start.optimized import (
    PredictedStart,
    Prediction,
    SpeculationCounts,
    digest_of,
)

__all__ = ["PredictedStart", "Prediction", "SpeculationCounts", "digest_of"]
