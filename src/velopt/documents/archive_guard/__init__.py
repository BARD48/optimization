"""Judge a ZIP file by its directory before unpacking, and hold it to that while unpacking."""

from velopt.documents.archive_guard.optimized import (
    ArchiveError,
    ArchiveFacts,
    ArchiveLimits,
    check_archive,
    extract_archive,
)

__all__ = ["ArchiveError", "ArchiveFacts", "ArchiveLimits", "check_archive", "extract_archive"]
