"""Let the writer report what it wrote, so that nobody opens the file again to count."""

from velopt.documents.carry_facts.optimized import WriteResult, is_unchanged, write_rows

__all__ = ["WriteResult", "is_unchanged", "write_rows"]
