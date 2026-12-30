"""Write one record for a stream, not one for each of its pieces."""

from velopt.measurement.record_per_stream.optimized import (
    StreamRecord,
    record_iterator,
    record_stream,
)

__all__ = ["StreamRecord", "record_iterator", "record_stream"]
