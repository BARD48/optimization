"""Hand finished pieces of a growing text to the next stage while the rest is still coming."""

from velopt.concurrency.pipelined_pieces.optimized import (
    Correction,
    CorrectionTooLate,
    Piece,
    PieceStream,
    sentence_end,
)

__all__ = ["Correction", "CorrectionTooLate", "Piece", "PieceStream", "sentence_end"]
