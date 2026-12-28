"""Read a growing file from where the last run stopped, also after a restart and a rotation."""

from velopt.io.resume_position.optimized import LineTooLong, PositionedReader

__all__ = ["LineTooLong", "PositionedReader"]
