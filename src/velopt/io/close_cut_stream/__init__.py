"""Close an async stream at the moment its consumer leaves."""

from velopt.io.close_cut_stream.optimized import closing_stream

__all__ = ["closing_stream"]
