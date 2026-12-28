"""Store a stream in a file block by block: hashed, counted and limited in one pass."""

from velopt.io.chunked_copy.optimized import CopyResult, Readable, StreamTooLarge, copy_stream

__all__ = ["CopyResult", "Readable", "StreamTooLarge", "copy_stream"]
