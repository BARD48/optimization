"""Look for a marker in a large or compressed stream without holding the stream."""

from velopt.memory.overlap_scan.optimized import ScanError, ScanLimit, contains_marker

__all__ = ["ScanError", "ScanLimit", "contains_marker"]
