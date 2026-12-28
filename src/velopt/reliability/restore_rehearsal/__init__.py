"""Restores a backup into a throwaway place and compares it with the manifest of its snapshot."""

from velopt.reliability.restore_rehearsal.optimized import (
    Rehearsal,
    rehearse_restore,
    restore_backup,
    write_backup,
)

__all__ = ["Rehearsal", "rehearse_restore", "restore_backup", "write_backup"]
