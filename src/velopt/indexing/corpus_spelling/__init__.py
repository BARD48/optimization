"""Restore letters that a query lost, from the spellings in the texts the caller may read."""

from velopt.indexing.corpus_spelling.optimized import (
    Restored,
    SpellingMap,
    fold_letters,
    restore_from_sample,
)

__all__ = ["Restored", "SpellingMap", "fold_letters", "restore_from_sample"]
