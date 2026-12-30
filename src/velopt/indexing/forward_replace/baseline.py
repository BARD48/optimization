"""The usual way: repair the first defect, build the new text, and start over."""

from __future__ import annotations

from collections.abc import Callable

from velopt.indexing.forward_replace.optimized import Repair


def replace_with_restart(
    text: str, find: Callable[[str, int], Repair | None], *, most: int = 100_000
) -> tuple[str, int]:
    """Repair until ``find`` is content with the whole text; return text and number of repairs.

    If a repair is itself found defective, this never ends. ``most`` turns that into a
    ``RuntimeError``.
    """
    count = 0
    while (repair := find(text, 0)) is not None:
        if count == most:
            raise RuntimeError(f"not finished after {most} repairs")
        text = text[: repair.start] + repair.text + text[repair.end :]
        count += 1
    return text, count
