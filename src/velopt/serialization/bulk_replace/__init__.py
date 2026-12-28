"""Replace a few letters in text without a table lookup for every character."""

from velopt.serialization.bulk_replace.optimized import fold_letters, letter_folder

__all__ = ["fold_letters", "letter_folder"]
