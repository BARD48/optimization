"""Hold many small records as encoded bytes and decode one when it is read."""

from velopt.memory.compact_records.optimized import CompactRecords, RecordError

__all__ = ["CompactRecords", "RecordError"]
