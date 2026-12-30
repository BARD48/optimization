"""Turn the bytes of a JSON answer into the text of each vector in one pass."""

from velopt.vectors.fused_pipeline.optimized import VectorError, vectors_to_text

__all__ = ["VectorError", "vectors_to_text"]
