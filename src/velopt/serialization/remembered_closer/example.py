"""Scan a short text, and count how much is searched when openers are never closed."""

from __future__ import annotations

from velopt.serialization.remembered_closer import baseline, scan_markup


class _Counting(str):
    """A text that adds up how many characters its ``find`` looks at."""

    searched = 0

    def find(self, sub: str, start: int = 0, end: int | None = None) -> int:  # type: ignore[override]
        at = super().find(sub, start, end)
        stop = at + len(sub) if at >= 0 else len(self) if end is None else end
        self.searched += max(0, stop - start)
        return at


def main() -> None:
    for span in scan_markup("Use `find`, **not** a [[loop]]. An escaped \\` stays, so does `this"):
        print(f"{span.kind:7} {span.text!r}")
    for label, scan in (("searching anew", baseline.scan_markup), ("remembering", scan_markup)):
        hostile = _Counting("[[x " * 2000)
        scan(hostile)
        print(f"{label:15} {len(hostile)} characters, {hostile.searched} searched")


if __name__ == "__main__":
    main()
